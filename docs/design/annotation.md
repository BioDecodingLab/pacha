# Annotation design: answers are records and the consensus rule derives the state

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Annotation, module BC1, hands out batches of sequences, records the answers of annotators and experts, and derives the state of each field with the consensus rule. The module is an event-sourced domain model with CQRS: every answer is a record, and SQLite read models answer the queries ([D-1050](../decisions.md#technology-of-the-modules)). The consensus vote is a Rust loop, so each rule exists once ([D-1046](../decisions.md#technology-of-the-modules)), and it adds whole millionths of a point, so every computer reaches the same total ([D-1044](../decisions.md#technology-of-the-modules)). The design has two files, BC1a and BC1b, because of the module's size, and this page merges them. The page holds 80 design classes, the services and stores, the path of one command and one query, and 230 operations by use case.

[D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) makes a saved record the event, and [D-1085](../decisions.md#design-points-fixed-before-the-code) and [D-1095](../decisions.md#design-points-fixed-before-the-code) make every computer draw the same random check. [D-1098](../decisions.md#design-points-fixed-before-the-code) gives Annotation's subscriber the default rule and fields of a new organisation. The three partition commands lock a level, create batches and end the lock, and a lock holds until 10 minutes after its holder's computer last answered ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). A take writes one assignment record, which counts only if it is among the first that the batch's limit allows ([D-370](../decisions.md#records-and-trust)). The subscriber judges each field again with the consensus rule after every answer, flag and rule version that arrives, so every computer derives the same states ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). Beside each field's state, the subscriber keeps the values of a Final field, or the values that the vote puts ahead on a field that is not Final ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)), so no reader runs the rule again ([D-1046](../decisions.md#technology-of-the-modules)). The rule's cases follow: a species answer counts at its own rank and at every rank above it ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)), a sensitive species needs experts ([D-741](../decisions.md#consensus-and-review)), a blank has its own weights and the detector's vote ([D-277](../decisions.md#consensus-and-review)), an expert's unknown is a vote ([D-748](../decisions.md#phase-2-requirements-september-to-november-2026)), and the experts of a flag or a sensitive species are waived while the organisation has none ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers. |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | `get_open_assignment` reads SQLite rows that the record files rebuild ([D-265](../decisions.md#records-and-trust)). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | A batch assignment creates its own answers, and the service only delegates. |
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it. | `record_sequence_answers` writes an `Answer` record for each field answered. |
| founding record | The first record of an organisation, which Synchronisation and membership writes when a founder creates the organisation. The founding record names the organisation and its first coordinator. | `found_organisation` writes it, and Annotation's subscriber reads its organisation to write the organisation's first rule. |
| field dependency | A link that makes a batch ask a second field together with the first, wherever the second is not Final yet (A66). | The count depends on the species, so a batch that asks the count asks the species too. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Annotation reads the size of a batch's media through `MediaView` ([D-1038](../decisions.md#technology-of-the-modules)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | Each command ends with `RecordOutbox.append`. |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `AnnotationSubscriber` keeps the checkpoint, so a record seen twice changes nothing ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived. | The draw of the random check hashes the notary stamp of the record that made a sequence's last field Final ([D-1085](../decisions.md#design-points-fixed-before-the-code)). |
| sequence | The media of one deployment taken close together; the unit that people annotate. | A sequence of three photos has one species field, one count field and so on. |
| annotation batch | A set of whole sequences that a coordinator prepares for one or more annotators, with the fields it asks. | `take_batch` gives a batch to an annotator. |
| assignment | A piece of work given to one person: a batch to work, or the fields of a sequence an expert escalates. The assignment is the thing that closes. | `hand_back_assignment` closes an assignment that its holder cannot finish. |
| take | The act by which a person issues a batch's assignment to herself, as the annotator of an annotation batch or the expert of a review batch. | `take_batch` writes the record of her take. |
| limit of a batch | The number of people that a batch may have: as many as its neediest answer needs when everyone agrees ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026)). | With a limit of 3, the fourth take that arrives is not counted. |
| answer | What one person records for one observation field of a sequence. The consensus rule counts it, and other voters cannot see it until the field is Final. | An annotator answers «species» with a value, or with «unknown». |
| proposal | An observation that a model made and that no human has yet dispositioned. | `accept_proposals` turns the proposals of a sequence into answers. |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree. | A rule version signed by a coordinator applies to every field of every computer. |
| log-odds | The points that one answer adds to the vote, ln(r / (1 − r)) for a reliability r. | An annotator at 0.80 adds ln 4, that is 1.386294 points. |
| lead | How many points the leading option of a field has above the next one. | Three annotators for «deer» against one for «goat» lead by 2.772588 points. |
| evidence level | What an export, an analysis or a dataset version requires of its observations, from the first level to the fourth: Final fields only, Final fields with the fields an expert answered, every human answer, or the models alone. | At every human answer, an export takes the «deer» that leads an Open species field ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| sensitive species | A species that the rule in force marks for protection, such as one listed as vulnerable or worse; its species field needs experts ([D-696](../decisions.md#consensus-and-review)). | The mountain tapir is sensitive, so three annotators cannot make its species Final. |
| settled rank | The finest rank of the taxonomy at which the answers to a species field meet the consensus rule ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). | Two annotators answer Leopardus tigrinus and a third answers Leopardus wiedii, so the settled rank is the genus. |
| species group | A group of species that the consensus rule treats together. | The small cats: Leopardus tigrinus, Leopardus wiedii and the genus Leopardus. |
| accepted rank | The rank that a coordinator accepts as enough for a species group, at which PACHA stops asking ([D-294](../decisions.md#phase-2-requirements-september-to-november-2026)). | Species for the tapir, and genus for small rodents. |
| blank | The answer that a sequence shows no animal, person or vehicle: the value «Vacía» of «Tipo de observación». | Four annotators answer blank where the detector found nothing. |
| disputed blank | A blank beside an answer that reports an animal, or beside a box of the detector. | An annotator answers «Animal» on a sequence that four others answered blank. |
| waiver of an absent expert | The rule's permission to make a field Final without the expert it needs, while the organisation has no active expert ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026)). | Before the organisation's first expert joins, four annotators make a flagged species Final. |
| review queue | The pool of doubtful fields: flagged, disputed, drawn for the audit or the random check, and individuals to confirm. | `doubt_field` puts a field in the queue (A104). |
| give-back | A specialist's return of one field of an escalation, with her reason, which ends her hold on the field and counts no vote of hers. | The specialist cannot tell two guans apart and gives the species field back. |
| prioritised set | The sequences that an expert releases in rank order, with the model that ranked them, until a coordinator cuts them into batches ([D-868](../decisions.md#phase-2-requirements-september-to-november-2026)). | The set of 148 sequences that a model expects to learn most from. |
| not-public mark | The mark «no público» on one medium that shows a person or a vehicle, which keeps its file out of every package until a coordinator lifts it ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). | A photo with a box of a person cannot be published. |
| random check | A sequence that PACHA draws at random among those with Final fields, for an expert to answer blind. | The share is 10% by default, a parameter of the consensus rule. |
| calibration | The record that sets each person's reliability per species group and field, learned from the fields an expert confirmed. | UC-47 prepares a calibration, and the coordinators sign it. |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Annotation's file holds the read models of batches, assignments and answers. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `take_batch` has its own address, and the window calls it when an annotator takes a batch. |

## Design classes

Each arrow shows how the messages of the design travel along its link: `-->` one way, `<-->` both ways, and `--` where no message uses the link yet (Object-Oriented Analysis and Design for Information Systems, §13.6). Where the files BC1a and BC1b differ, the page draws every direction that either file holds, because the book makes a link two-way once any diagram sends a message the other way. A7, for example, is two-way in BC1a and runs from `BatchAssignment` to `Batch` in BC1b, so the page draws it both ways.

The following diagram shows the classes that distribute work:

```mermaid
classDiagram
    class Batch {
        <<abstract>>
    }
    class AnnotationBatch
    class ReviewBatch
    class BatchMembership
    class Assignment {
        <<abstract>>
    }
    class BatchAssignment
    class Escalation
    class AssignmentClosing {
        <<abstract>>
    }
    class HandBack
    class Reassignment
    class Cancellation
    Batch <|-- AnnotationBatch
    Batch <|-- ReviewBatch
    Assignment <|-- BatchAssignment
    Assignment <|-- Escalation
    AssignmentClosing <|-- HandBack
    AssignmentClosing <|-- Reassignment
    AssignmentClosing <|-- Cancellation
    Batch "1" <--> "*" BatchAssignment : A7
    AnnotationBatch "1" --> "*" BatchMembership : A231
    Assignment "1" --> "0..1" AssignmentClosing : A201
```

The following diagram shows the classes that hold answers:

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    class Answer
    class Proposal
    class FieldOfASequence {
        state
        final_kind
        lead
    }
    class Message
    class ReviewQueueEntry
    class BehaviourSpan
    class NotPublicMark
    class Assignment
    Observation <|-- Answer
    Observation <|-- Proposal
    FieldOfASequence "1" <--> "*" Observation : A80
    FieldOfASequence "1" --> "*" Message : A95
    FieldOfASequence "1" <--> "*" ReviewQueueEntry : A104
    Observation "1" --> "*" BehaviourSpan : A88
    Observation "0..1" --> "*" NotPublicMark : setBy A61
    Assignment "0..1" --> "*" Answer : A85
```

The following diagram shows the classes of the consensus rule and its calibration:

```mermaid
classDiagram
    class ConsensusRule
    class Calibration
    class Reliability {
        <<abstract>>
    }
    class GroupReliability
    class FieldReliability
    class ModelPrecision
    class Audit
    class ObservationField
    class SpeciesGroup
    ConsensusRule "*" --> "*" ObservationField : A114
    ConsensusRule "1" --> "*" Calibration : A115
    Calibration "1" --> "*" Reliability : A119
    Reliability <|-- GroupReliability
    Reliability <|-- FieldReliability
    SpeciesGroup "1" -- "*" GroupReliability : A121
    ObservationField "1" -- "*" FieldReliability : A122
    Calibration "1" --> "*" ModelPrecision : A126
    ConsensusRule "1" --> "*" Audit : A236
    Audit "0..1" -- "0..1" Calibration : A237
```

The following table says what the 80 classes do:

| Class | Kind | What it does |
|---|---|---|
| `Annotation` | service | Receives each operation of the module from the local API and delegates to the domain classes (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `AnnotationSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026); [D-1093](../decisions.md#design-points-fixed-before-the-code): one adapter for each old version of a record type). |
| `Batch`, `AnnotationBatch`, `ReviewBatch`, `BatchMembership`, `HeldField`, `Freeing`, `PrioritisedSet`, `PartitionLock` | entity | A batch of sequences or of doubtful fields, which sequence a batch holds and frees, the ranked set of sequences to annotate next, and the lock a coordinator holds while she partitions. |
| `Assignment`, `BatchAssignment`, `Escalation`, `AssignmentClosing`, `HandBack`, `Reassignment`, `Cancellation`, `GiveBack` | entity | A piece of work given to one person, how it closes, and the return of an escalated field. |
| `Observation`, `Answer`, `Proposal`, `BoundingBox`, `Track`, `BehaviourSpan`, `NotPublicMark`, `FieldOfASequence` | entity | What was recorded for a field of a sequence, by a person or a model, with its boxes, tracks, behaviour spans and not-public marks. |
| `ShownField`, `Discard` | entity | The moment a coordinator shows the answers of a field (A91), and the discard of an answer (A200). |
| `Message`, `MessageErasure`, `ReviewQueueEntry` | entity | A message on a field, the erasure of its text, and one doubtful field in the review queue. |
| `ConsensusRule`, `FieldConsensusSetting`, `GroupConsensusSetting`, `SpeciesConsensusSetting`, `NumberFieldSetting`, `DrawingWeight` | entity | A signed version of the rule, with its settings for a field, a taxonomic group, a species, a number field and drawn boxes. |
| `Calibration`, `CalibrationPrepared`, `Reliability`, `GroupReliability`, `FieldReliability`, `ModelPrecision`, `RoleAverage`, `Audit`, `AuditDisagreement`, `OrganisationSettings` | entity | The calibration, the reliability of a person, the averages that a calibration measures for each role and the precision of a model, the audit, and the settings of the organisation that Annotation owns. |
| `ObservationField`, `NumberField`, `FieldValue`, `ValueImport`, `ValueChange`, `SpeciesGroup`, `TaxonomicGroup`, `Species`, `ThreatCategoryProposal`, `RemovalRecord` | entity | The fields that an organisation defines and their values, the species with their groups, and the record of a removal ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `Individual`, `Characteristic`, `ReferencePhoto`, `Merge` | entity | The catalogue of individuals: an animal recognised by its marks, its characteristics, its reference photos and the merge of two entries. |
| `Interval` | value | A start and an end, for the period of a membership or a hold ([D-1063](../decisions.md#rules-of-the-code)). |
| `TrustedClock`, `RecordOutbox`, `CloudStamp` | service | The cloud store's time ([D-371](../decisions.md#records-and-trust)), and the outbox and the stamp of arrival, which BC2 owns (strike S9, [D-370](../decisions.md#records-and-trust)). |
| 12 views | view | Read people, media, models, surveys, verdicts, time limits, dataset versions, stations, cards, packages, the model and the organisation from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `LocalStore`, `LocalWorkStore`, `BackupPort` | port | The local store of this computer, its unsaved work, and the backups that drop erased text ([D-1063](../decisions.md#rules-of-the-code): a protocol for every outside service). |

`RoleAverage` sits in BC1b, whose contracts use it ([D-1120](../decisions.md#design-points-fixed-before-the-code)). Its one link, A123 to its calibration, stays undecided in direction while no message uses it.

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of Annotation | The read models: batches, assignments, fields of sequences, answers, tracks, messages and the rest. Only Annotation writes it, and the record files rebuild it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-265](../decisions.md#records-and-trust) |
| Record files | Every answer, flag and message as a record. The state of a field is derived from its answers and never stored. | [D-1050](../decisions.md#technology-of-the-modules), [D-235](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Rust vote | The consensus vote adds integer points, so the fingerprints that computers compare match. | [D-1046](../decisions.md#technology-of-the-modules), [D-1044](../decisions.md#technology-of-the-modules) |
| Random check | Each computer hashes three texts joined by «\|»: the sequence's identifier, the number of the rule version in force when its last field became Final, and the arrival stamp of the record that made that field Final, in UTC at the precision of its notary stamp. The first 8 bytes of the SHA-256, divided by 2^64, give a value from 0 to 1; the draw takes the sequence when the value falls below the share, and no record is stored for the draw. | [D-1085](../decisions.md#design-points-fixed-before-the-code), [D-1092](../decisions.md#design-points-fixed-before-the-code), [D-1095](../decisions.md#design-points-fixed-before-the-code) |
| Worked example of the draw | Sequence `0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57` under version 3, stamped `2026-05-04T14:05:09Z`, gives the first bytes `0x404d88fd879e1b5b`, that is 0.2512, so a share of 10% leaves it out and one of 30% draws it. The stamp ends in «Z» and drops the trailing zeros of its fraction, as the notary stamp writes its time, so 14:05:09.120 UTC becomes `14:05:09.12Z`. | [D-721](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1092](../decisions.md#design-points-fixed-before-the-code), [ADR-0040](../adr/0040-the-draw-uses-values-every-computer-holds.md) |
| `RecordOutbox` and `CloudStamp` | Owned by BC2; each command appends its records in one call. | strike S9, [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `LocalWorkStore` | `LocalWorkTables` keeps each person's unsaved work, each coordinator's last batch sizes and the people who closed the guide in four tables of Annotation's file, and each change reaches the disk before the call returns. A replay keeps the tables, which stay out of `REBUILT`, because the work is no record and no record file could give it back. | [D-1050](../decisions.md#technology-of-the-modules), [D-577](../decisions.md#records-and-trust), [D-1114](../decisions.md#how-the-coding-runs) |
| Parts of a take | The core gives `take_batch` three parts: Synchronisation's `PeopleView`, `LocalStoreDisk` over the folder of Media's local store, and the kernel's `MediaView`, which reads Media's file, Annotation's `BatchView`, the Field register's `DeploymentView` and that folder. The core does not hand it `ConsensusLimits` yet, so no take is refused for a limit until #733. | [D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-593](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Parts of a partition | The core gives `PartitionReads` the adapter `PartitionViews`, which reads the Field register's `SurveyView` and `DeploymentView`, Media's `SequenceView`, the `ModelsView` of Models and datasets, and Annotation's own batches and tracks. `LockMarkFiles` serves `LockHeartbeats` with one file per lock in the coordinators' folder of the store that the exchange reaches. | [D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-904](../decisions.md#phase-2-requirements-september-to-november-2026), [D-354](../decisions.md#privacy-and-storage) |
| `AnnotationSubscriber` | Handles 44 reactions of the contracts: it writes the default consensus rule, fields, field dependencies and starting values of a new organisation from its founding record, applies each verified record in stamped order, puts a doubted model label in the annotators' check, derives the state and the review queue's entries of each field with the consensus rule, and reads the changed cameras, stations and new sequences through views. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1098](../decisions.md#design-points-fixed-before-the-code) |

[D-1098](../decisions.md#design-points-fixed-before-the-code) gives the subscriber the links A113 and A186, which tie the default rule and each default field to the organisation, because each module gives identifiers only to its own records ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

### What the subscriber writes at a founding

`FoundingRecordHandler` writes the following rows when the founding record reaches Annotation's subscriber: first while the record waits in the outbox, and again when it arrives. Their values live in `defaults.py`:

| Table | What the handler writes | Source |
|---|---|---|
| `consensus_rule` | Version 1 of the rule, signed by the founder, with the defaults of [UC-37](../use-cases/UC-37.md), linked to the organisation (A113) and in force from the record's arrival (A204). Version 1 holds no species group, since a coordinator forms the groups in a later version ([UC-37](../use-cases/UC-37.md)). | [D-692](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1098](../decisions.md#design-points-fixed-before-the-code) |
| `observation_field` | The six fields of [UC-43](../use-cases/UC-43.md), linked to the organisation (A186), open to every member, with their Spanish names and English translations. | [D-808](../decisions.md#phase-2-requirements-september-to-november-2026), [D-807](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `observation_field_dependents` | One row for each entry of the column «Depends on» in the table that follows: the count, the sex and the life stage depend on the species (A66). | [D-510](../decisions.md#phase-2-requirements-september-to-november-2026), [D-805](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `number_field` | The unit of «Cuántos», empty, since no document gives the count a unit. | [D-803](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `field_value` | The 21 starting values of the four list fields, each linked to its field (A65) with its position in the field's list. A starting value is neither shown first nor retired, and its time of addition is the record's own time. | [D-808](../decisions.md#phase-2-requirements-september-to-november-2026), [D-807](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs) |

The following table gives each default field, in the order of UC-43:

| Field | Kind | Several values | Answers | Level | Fixed | Depends on | Camtrap DP column |
|---|---|---|---|---|---|---|---|
| «Especie» | species | no | one per animal | nominal | no | none | `scientificName` |
| «Cuántos» | number | no | one per animal | ratio | yes | «Especie» | `count` |
| «Tipo de observación» | list | no | one per animal | nominal | yes | none | `observationType` |
| «Sexo» | list | no | one per animal | nominal | no | «Especie» | `sex` |
| «Etapa de desarrollo» | list | no | one per animal | ordinal | no | «Especie» | `lifeStage` |
| «Qué hace» | list | yes | time ranges along the track | nominal | no | none | `behavior` |

[D-802](../decisions.md#phase-2-requirements-september-to-november-2026) fixes «Cuántos» and «Tipo de observación», [D-804](../decisions.md#phase-2-requirements-september-to-november-2026) gives the behaviour its time ranges, and [D-793](../decisions.md#phase-2-requirements-september-to-november-2026) makes the life stage ordinal. [D-510](../decisions.md#phase-2-requirements-september-to-november-2026) makes a batch that asks the count, the sex or the life stage ask the species too, and [D-805](../decisions.md#phase-2-requirements-september-to-november-2026) widens that rule to any field. The English names are the dictionary's terms, since no document gives other ones.

Three rules keep every computer on the same rows:

- Each row takes an identifier derived from the founding record's, and a value's identifier also derives from its field's role and its Spanish name. Every computer that receives the record therefore holds the same rows, and a second handing writes nothing (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).
- The handler writes the rows while the record waits, so the founder's computer shows the organisation at once. The arrival moves only the start of the version's span, because a later version of the rule may already have closed its end ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A record that fails the arrival check gives no row, and the rows it gave while it waited go ([D-370](../decisions.md#records-and-trust)).

The values stay fixed once a release carries them, because a founding record must give the same rows on every computer and in every replay (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A release that changed a default would give one organisation two versions of it, on computers of different releases. The tests pin the rule's values to [UC-37](../use-cases/UC-37.md), the fields to [UC-43](../use-cases/UC-43.md), and the starting values to the planner's ruling. An organisation changes a default only through its own signed acts in those use cases.

### The starting values of the list fields

The planner decided the texts of the starting values on 18 November 2026 under [D-1114](../decisions.md#how-the-coding-runs), because the approved documents gave no English names and no definitions. Each value keeps its place in the column `position`, which the class diagram lacks: [UC-43](../use-cases/UC-43.md) shows a field's values in order, and the agreement on the life stage reads that order ([D-793](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives the values that the export writes as Camtrap DP terms, in their order:

| Field | Spanish name | English name | Camtrap DP term |
|---|---|---|---|
| «Tipo de observación» | «Animal» | Animal | `animal` |
| «Tipo de observación» | «Persona» | Person | `human` |
| «Tipo de observación» | «Vehículo» | Vehicle | `vehicle` |
| «Tipo de observación» | «Vacía» | Blank | `blank` |
| «Sexo» | «Macho» | Male | `male` |
| «Sexo» | «Hembra» | Female | `female` |
| «Etapa de desarrollo» | «Adulto» | Adult | `adult` |
| «Etapa de desarrollo» | «Juvenil» | Juvenile | `subadult` |
| «Etapa de desarrollo» | «Cría» | Young | `juvenile` |

The values come from the annotation screen of the Figma. Their terms come from the dictionary's row `observationType`, from [D-353](../decisions.md#phase-2-requirements-september-to-november-2026) for the life stage, and from the standard for the sex. The screen lists the oldest stage first, the reverse of the ordinal order of [D-793](../decisions.md#phase-2-requirements-september-to-november-2026), and the reversed order keeps every distance between two stages.

«Qué hace» takes the twelve values of [D-808](../decisions.md#phase-2-requirements-september-to-november-2026), in the following order, each with the one-line definition that the annotator reads. The twelve values carry no Camtrap DP term, since the export writes their English names:

| Spanish name | English name | Spanish definition | English definition |
|---|---|---|---|
| «Camina» | Walks | «Avanza al paso.» | Moves at a walk. |
| «Corre» | Runs | «Avanza a la carrera.» | Moves at a run. |
| «Come» | Eats | «Come, pasta, ramonea u hoza en busca de comida.» | Eats, grazes, browses or roots for food. |
| «Bebe» | Drinks | «Toma agua.» | Takes water. |
| «Olfatea» | Sniffs | «Huele el suelo, una planta, el aire u otro animal.» | Smells the ground, a plant, the air or another animal. |
| «Marca» | Marks | «Deja olor, orina, heces o rasguños para marcar su territorio.» | Leaves scent, urine, dung or scratches to mark its territory. |
| «Vigila» | Watches | «Se detiene alerta, con la cabeza alta.» | Stops, alert, with its head up. |
| «Mira la cámara» | Looks at the camera | «Mira hacia la cámara.» | Looks towards the camera. |
| «Descansa» | Rests | «Está echado, sentado o quieto.» | Lies, sits or stands still. |
| «Se acicala» | Grooms | «Se lame, se rasca o se limpia.» | Licks, scratches or cleans itself. |
| «Con otro animal» | With another animal | «Se relaciona con otro animal: juega, pelea, lo sigue o lo amamanta.» | Interacts with another animal: plays, fights, follows or nurses it. |
| «Trepa o está posado» | Climbs or perches | «Sube a un árbol o a una roca, o está posado en lo alto.» | Climbs a tree or a rock, or perches up high. |

No list holds «No sé» or «No se ve», because an answer of either kind holds no value. An annotator's unknown is a flag and an expert's unknown a vote ([D-564](../decisions.md#phase-2-requirements-september-to-november-2026), [D-748](../decisions.md#phase-2-requirements-september-to-november-2026)), and a not visible answer counts in every field ([D-254](../decisions.md#phase-2-requirements-september-to-november-2026)). The dictionary's unknown is that answer, and unclassified marks an observation that nobody classified, so neither enters the list of «Tipo de observación».

## How a command travels

A command enters through the local API, which calls `Annotation`. The service checks the state the guards need, then delegates to the domain classes, which create the records, and it appends the act's records to the outbox. The following steps follow `record_sequence_answers` (UC-02):

1. The local API calls `record_sequence_answers(annotator, assignment, sequence, answer)`.
2. `Annotation` finds the assignment and asks it four questions: whether it is open, whether it holds the sequence, whether her roles may answer each field she names, and whether each field asked of her has an answer.
3. `Annotation` reads the trusted time once and finds the field of the sequence for each field and track. `Track.add_field` creates each field that the track lacks.
4. The assignment creates the `Answer` along A85, with that time.
5. When the annotator marks a behaviour span, a not-public mark or a doubt, the answer or the field creates it with the answer's time.
6. On her first work on the assignment, the assignment records that it was opened.
7. `Annotation` appends every record of the act to the outbox in one call.

The code departs from the sequence diagram at steps 3 and 7: the diagram creates no field, reads the clock inside `answer_field` (message 8.1) and appends after each record (messages 9 to 17). One reading gives every record of the act the same moment, and one append lets a refusal on a later track write nothing, so the act is saved whole or not at all (QA-4). The following diagram shows the steps as built:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant A as Annotation
    participant S as BatchAssignment
    participant F as FieldOfASequence
    participant N as Answer
    participant O as RecordOutbox
    API->>A: 1 record_sequence_answers(annotator, assignment, sequence, answer)
    A->>S: 3-6 is_open(), holds_sequence(), asks_every_field_of(), leaves_asked_field_blank()
    A->>A: 8.1 now(), read once
    A->>F: 7 find_field_of(sequence, field, track), or create the field that the track lacks
    A->>S: 8 answer_field(annotator, field, field_answers, time)
    S->>N: 8.2 create(field, classified_by, assignment, time, field_answers)
    A->>N: 10, 12 mark_behaviour(), mark_not_public()
    A->>F: 14 write_doubt(annotator, doubt, answer)
    A->>S: 16 open(time)
    A->>O: 9-17 append(every record of the act)
```

The reactions of other modules start from the record ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Media notes that the sequence has an answer, so its card no longer regroups.

## How a partition locks, accepts and abandons

The commands `lock_partition`, `accept_partition` and `abandon_partition` of UC-06 are built. Each writes its act as records in one call to the outbox, and the subscriber derives the rows when the bus hands the records over ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table gives the records of each command:

| Command | Records, in order | Rows derived |
|---|---|---|
| `lock_partition` | `PartitionLock`, whose identifier is the lock's | `partition_lock` |
| `accept_partition` | For each annotation batch, `AnnotationBatch` and one `BatchMembership` per sequence; for each review batch, `ReviewBatch` and one `HeldField` per doubtful field; then `RemovalRecord` of the lock | `batch`, `annotation_batch`, `annotation_batch_asked_fields`, `batch_membership`, `review_batch`, `held_field`, `removal_record` |
| `abandon_partition` | `RemovalRecord` of the lock; the window then drops the proposal it shows | `partition_lock`, `removal_record` |

A mark is the instant at which the holder's computer last told the cloud store that its lock lives. The following table gives the rules of the lock:

| Rule | What the code does |
|---|---|
| Collision | Two locks collide when they are of one kind and their levels share a sequence ([D-535](../decisions.md#phase-2-requirements-september-to-november-2026)). The lock keeps the sequences of its level in its record, so every computer judges a collision from the records alone. |
| First arrival holds | The handler replays locks in arrival order and gives no row to a lock that a rival of an earlier arrival holds. A lock that only waits never decides ([D-370](../decisions.md#records-and-trust), [D-488](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Removal that waits | A removal that only waits ends its lock for every read of the module, through its row in `removal_record`, while the lock's own row stays until the removal arrives. A lock that loses on arrival takes the rows of the removals that name it, so the author's file equals a replay of the arrived records. |
| Lapse | A lock holds until 10 minutes after its last mark, and its own record counts as the first mark ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)), so a lapsed lock blocks no other coordinator ([UC-06 E6](../use-cases/UC-06.md)). The service reads the marks, and `accept_partition` raises `PartitionLockLapsed` for a lapsed lock. |
| Made again | A coordinator who locks again with her own identifier and scope writes no record and marks the lock alive; another lock's identifier raises `ValueError`. |
| One batch for a sequence | Before any record leaves, `accept_partition` refuses a proposal that names a sequence twice, asks no field, holds no sequence, or holds one that an open batch holds already. |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Outside reads | `PartitionViews` serves `PartitionReads` through view methods added to each owner, since the design names none, and `LockMarkFiles` serves `LockHeartbeats`. |
| Deployments of a level | A level of stations keeps to the scope's survey when the scope names one, since a request locks the level her scope names ([D-535](../decisions.md#phase-2-requirements-september-to-november-2026)). A deleted deployment enters no level of a survey, of stations or of deployments ([D-390](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Prioritised set | `release_prioritised_set` keeps the sequences in the order in which the expert ranked them, and that order gives each sequence its rank ([UC-06 V3.2](../use-cases/UC-06.md), [D-533](../decisions.md#phase-2-requirements-september-to-november-2026)). A partition of the set leaves out the sequences of a deleted deployment ([D-390](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Lock marks | A lock's mark is the file `coordinators/partition-locks/<lock>` beside the shared folder, holding the trusted time in RFC 3339 UTC. A missing file, or one without an instant and its offset, counts as no mark, so the lock lapses 10 minutes after its record ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs)). |
| Lock before a sign-in | `lock_partition` appends its record, then marks the lock, so before any sign-in its record waits in the outbox and the call answers 503, since no store keeps the mark ([D-263](../decisions.md#privacy-and-storage)). |
| What the lock row keeps | The `scope` column holds the scope, the covered sequences, the lock's time and its arrival, which the handler needs to judge a collision. |
| Readable code | Survey code, creation day in UTC and the last four characters of the batch identifier ([D-348](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Difficulty | The proposal's share from 0 to 1 gives the class easy, medium or hard by thirds, since no decision gives band edges ([D-328](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Override and rank | `ProposedBatch` carries no marker for an overridden difficulty, so Q5 of `accept_partition` waits for a field in the data class. Nor does it carry a rank, so `accept_partition` and `get_adjusted_proposal` read each rank from the set that her lock holds ([D-1114](../decisions.md#how-the-coding-runs)). |
| Ranks of an adjusted proposal | `get_adjusted_proposal` reads the ranks only from a set that a lock of hers holds now, so a lapsed or ended lock gives none ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). The priority of each proposed batch must also be the one that the set gives, so a station's proposal takes no rank from a set that she locks beside it ([D-533](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Species group | The record keeps the group's name and, in `cut_by`, the identifier of the group with that name, or none when no group has it (A110). A batch's summary reads the name of the group that `cut_by` identifies. |
| Row of a doubtful field | A doubt names a sequence and a field, so `held_field` keeps the field's row that arrived first; of the rows with one stamp, the row without a track comes first, then the lowest identifier. The coordinator's computer picks the row while the batch waits and again when the holding arrives, so it keeps the same row as the others even when two files share a stamp (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Doubtful field with no arrived row | A row whose record waits is on its author's computer alone, so no review batch keeps it ([D-370](../decisions.md#records-and-trust)). A `HeldField` record that arrives before every row of its field gives no row on any computer, a replay included. |
| Animals of a doubtful field | `held_field` keeps one row, while each animal has a row of its own, so the take, the offer, the figures of a batch, the needs that UC-07 lists and the preview of a rule read `DoubtRows.held_by` ([UC-16 V4](../use-cases/UC-16.md)). `held_by` gives the arrived rows of the field that are Final, that still need an expert, or that the batch keeps for a field with no entry in the review queue, without those of an ended track. |
| Row that asks an expert | A row of `held_by` asks an expert while it is not Final or, outside an experts' check, while an entry of the review queue waits on it, so a Final field that waits keeps its batch on offer ([UC-16 V14](../use-cases/UC-16.md), [D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). `RowInReview.asks_an_expert` holds this rule and `answers_asked` its number: the answers that the rule still needs, or one on a Final row that waits ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Final row in an experts' check | A Final row that waits asks nobody in an experts' check, so the check stays out of the coordinators' list of batches to distribute. PACHA cuts one check for each expert taking part ([UC-47 V6](../use-cases/UC-47.md)), and a common review batch takes the field to an expert ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Final row and a specialist | A Final row that waits is work for an expert alone, because `record_answer` refuses a specialist's answer on a Final field ([UC-16 V9](../use-cases/UC-16.md)). A coordinator therefore cannot name a specialist on a review batch whose only work is such rows. |
| Kept row after a discard | The row that a batch keeps for a field with no entry stops counting once a coordinator discarded an answer on the field, as after the discard of the flagged answer that sent the field to review ([UC-06 V5](../use-cases/UC-06.md)). An experts' check still asks for every row it keeps ([UC-47 V6](../use-cases/UC-47.md), [D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Animal that still needs an expert | An animal needs an expert while an entry of the review queue waits on its row, and also after an expert's or a specialist's answer ended that wait and left the row not Final ([UC-07 V3](../use-cases/UC-07.md), [D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). Example: two annotators name the tapir, a sensitive species, two name a deer and one expert agrees on the tapir, so PACHA offers the batch to a second expert, whichever animal's row the batch keeps. |
| Animal that nobody doubted | The Open row of an animal that nobody doubted is no work in a review batch, even when the batch keeps that row because it arrived first, while an experts' check asks for each row that it keeps ([UC-06 V5](../use-cases/UC-06.md), [UC-47 V6](../use-cases/UC-47.md)). Example: an annotator flags Animal 1 and another one answers Animal 2, so PACHA offers the batch to no other expert once two experts agree on Animal 1. |
| Who finished a doubtful field | An expert who worked on a doubtful field has nothing left on it once she answered, or escalated to nobody, every animal of it that still needs an expert ([UC-16 V4](../use-cases/UC-16.md)). Example: she answered Animal 1, and a later flag on Animal 2 offers her the batch again, while an Animal 3 that nobody doubted keeps no sequence left for her. |
| An escalated animal | An escalation of one animal's row ends the holding of the whole field, because a `HeldField` record names no animal, so the other animals leave her batch too ([UC-16 V13](../use-cases/UC-16.md)). Their doubts go back to the review queue, and the planner may give the holding a track ([D-1114](../decisions.md#how-the-coding-runs)). |
| Field whose answers she showed | While another expert is active, a field is no work of hers once she answered, escalated or showed as a coordinator every row of it that asks an expert ([UC-16 E9](../use-cases/UC-16.md), [D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs), reopenable). The offer then leaves its batch out for her, `take_batch` refuses her, and a coordinator cannot name her on it. |
| The only active expert | PACHA still offers her a field whose answers she showed, marked not blind, because no other expert is active ([UC-16 E9](../use-cases/UC-16.md), [D-782](../decisions.md#phase-2-requirements-september-to-november-2026)). `reviewing.is_only_expert_among` tells whether a person is that expert. |
| Another expert | Another expert is another active person who holds the expert role in force, so a specialist never counts ([UC-16 E9](../use-cases/UC-16.md)). An expert who showed the field too still counts, and the field then waits for the annotators' votes, a specialist or a new expert ([D-787](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Abandoning twice | A lock that ended leaves nothing to remove, and the window still drops the proposal ([UC-06 V4](../use-cases/UC-06.md)). |
| Proposal on this computer | No step of the contracts keeps a proposal on this computer, so `drop_proposal` finds nothing to drop, and the window drops the proposal that it shows ([UC-06 V4.2](../use-cases/UC-06.md)). |
| Coordinators only | An annotation batch is for coordinators only when any field it asks is kept to them. A review batch is for coordinators only when any field it holds is kept to them, whichever of its records arrives first ([D-1021](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Lapse in the handler | The handler cannot read the marks, which are not records, so a lock blocks no rival lock made 10 minutes or more after that lock, even while its holder marks it alive. The rival's `accept_partition` checks only her own lock, so both coordinators can create open batches over one sequence until a design makes the marks records. |
| Arrival of batches | Only the lock judges arrival, so a batch that loses to another coordinator's earlier batch (UC-06 step 4) waits for a task that keeps each row's arrival. Until then, two coordinators whose locks raced can each create an open batch over one sequence, which the use case's postcondition forbids. |

## How a take issues an assignment

`take_batch` (UC-01) writes one `BatchAssignment` record, whose identifier is the assignment's, and names the person as author, holder and issuer. The subscriber derives the rows `assignment` and `batch_assignment` from it ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The service makes the following checks in the order of the sequence diagram, and each refusal writes nothing:

| Check | Exception | Rule |
|---|---|---|
| She is active and holds the role the batch needs: annotator or expert. | `HolderMayNotTake` | UC-01 E4, [D-413](../decisions.md#phase-2-requirements-september-to-november-2026) |
| The batch is not Cancelled or Deleted, and no lock that holds covers it. | `BatchNoLongerOnOffer` | UC-01 E7 |
| The batch is on offer and holds a field that she has not answered and her roles may answer: a field without a Final value or, in a review batch, also a Final one that waits for an expert. A discarded answer counts as none. | `BatchNothingLeftForHolder` | UC-01 E2, [D-955](../decisions.md#privacy-and-storage), [D-521](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Fewer people hold the batch than its limit. | `BatchNothingLeftForHolder` | UC-01 E2, [D-901](../decisions.md#phase-2-requirements-september-to-november-2026) |
| The batch's media fit in the room above the 2 GB the disk keeps free. | `NoRoomForBatchMedia` | UC-01 E5, [D-593](../decisions.md#phase-2-requirements-september-to-november-2026) |

The take does not test P3, the rule that a person holds at most one unfinished assignment of each kind. P3 is a precondition of the contract, so the lists of offered batches check it (UC-01 E1.1), and the operation leaves it to its caller, as the sequence diagram's note says.

The author's computer keeps its own take at once, as rows with no arrival. The assignment shows only once the take counts (UC-01 main.4, E9). When the record arrives, the handler counts the take if its batch is still there and fewer people than the limit hold it through takes that arrived earlier. Every computer replays the same order and keeps the same takes ([D-370](../decisions.md#records-and-trust), [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). A take that does not count loses its rows. A waiting take never counts against an arrival, and a second handing of a record gives the same verdict ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

### How PACHA counts the places of a batch

PACHA gives a batch no more people than its answers need, since an extra answer changes nothing and costs a volunteer her time ([D-541](../decisions.md#phase-2-requirements-september-to-november-2026), [UC-07](../use-cases/UC-07.md) E7). `ConsensusLimits` in `src/pacha/annotation/consensus/limits.py` counts the places in three steps:

1. For each field that is not Final, the consensus rule says how many more people the field takes if everyone agrees from now on. An annotation batch counts annotators, and a review batch counts experts and specialists alike ([D-545](../decisions.md#phase-2-requirements-september-to-november-2026)). A Final field that waits in the review queue takes one expert.
2. The count subtracts the people who hold the batch and will still answer that field. The rest are the places that the field leaves free.
3. The batch has the places that its people fill plus those that its neediest field leaves free.

A batch therefore gains places whenever an answer needs more people than the batch has, whether the answers agree or not ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026), [D-905](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table follows one annotation batch, with three answers that name three different things on one sequence:

| Moment | People of the batch | More people that the field takes | Holders who will answer it | Places |
|---|---|---|---|---|
| Nobody took the batch. | 0 | 3 | 0 | 0 + 3 = 3 |
| Three annotators took it. | 3 | 3 | 3 | 3 + 0 = 3 |
| The three answered, and no two agree. | 3 | 3 | 0 | 3 + 3 = 6 |
| A fourth annotator took it. | 4 | 3 | 1 | 4 + 2 = 6 |

An annotator answers a sequence once, so a holder who answered it answers no animal that comes later. If three annotators answered a sequence and a second animal then arrives, its species takes three other people, and the batch has 3 + 3 = 6 places while the three still hold it.

A review batch counts in the same way. Of 21 doubtful fields, 13 take one expert who agrees and 8 take two, so the batch has two places ([UC-07](../use-cases/UC-07.md) V3). An expert receives a doubtful field one animal at a time, so a holder who answered one animal still answers the others ([UC-16](../use-cases/UC-16.md) V4). An animal that nobody doubted takes no expert, because the count reads the rows that `DoubtRows.held_by` gives, as the offer does.

Each take is judged by the records that arrived before it, so every computer keeps the same takes ([D-370](../decisions.md#records-and-trust), [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). An answer, a removal, a completion or an escalation that still waits on its author's computer changes no count there. The offer, the command that takes or names a person and `list_batch_needs` read the same count, so a screen offers no place that the arrival of a take would refuse at that moment.

The following points of the count go beyond the design. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| People of a batch | `BatchPeople` parts the people into those who hold the batch and those who finished it, and `Batch.people` and the port `BatchLimits` take it. A person who finished answers no more, so a field that stays open counts on the holders alone ([UC-07](../use-cases/UC-07.md) V8). |
| A person who comes back | A person whose answers were discarded after she finished needs a free place as anybody does, and the field that lost her answer gives it ([UC-07](../use-cases/UC-07.md) V5). The command and the arrival now compare the same two numbers. |
| A field that nobody answered | A sequence gets the row of a field once an animal or an answer gives it one, so a batch may ask a field that has no row beside one that is Final. That field takes the people of an ordinary species ([D-269](../decisions.md#consensus-and-review)), unless the vote calls every animal of the sequence blank, which leaves nothing to describe ([D-277](../decisions.md#consensus-and-review)). |
| An answer that does not count | An answer that arrived after its assignment closed gives no vote, and PACHA still does not ask its author again. The count therefore expects no other answer from her, whereas a discarded answer counts as none ([D-521](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Answers that a reassignment discards | The count treats them as given by nobody, in the command and at the arrival of the new assignment, whose mark names them. The records of one act arrive in a random order, so the verdict would otherwise depend on that order ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| A sequence freed as complete | Its fields are Final, so they add nobody, and the count reads them all the same. When a reassignment discards the answers that made one Final, the batch holds that sequence again ([UC-43](../use-cases/UC-43.md) Update step 4), and its field adds the people it needs. |
| What leaves no work | A sequence in repair, a withdrawn sequence and an animal whose removal arrived add no place ([D-301](../decisions.md#phase-2-requirements-september-to-november-2026), [D-537](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Batches of one expert | An experts' check batch has one place, because PACHA cuts it for one expert ([UC-47](../use-cases/UC-47.md) V6). |
| Final fields that wait | A Final field takes one expert for the blind answer to a draw ([D-721](../decisions.md#phase-2-requirements-september-to-november-2026)), in place of an expert who was waived ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026)) or on a disagreement of the audit ([D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). The next answer of an expert or a specialist to arrive ends each of these waits. |
| A holder who showed the field | She leaves the field to another expert, so she fills no place for it and the batch has room for that expert ([UC-16 E9](../use-cases/UC-16.md), [D-1114](../decisions.md#how-the-coding-runs), reopenable). Only a show whose record arrived counts, so every computer counts the same places ([D-370](../decisions.md#records-and-trust)). |
| Doubts from an analysis | An expert's doubt from an analysis ends once the field is Final, whoever made it Final, so that field takes nobody ([D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). `mark_recorded_doubts` ends this wait and the audit's in the stored entries, and `DoubtRows.held_by` works both out again, since a discard that it foresees may open a field whose entry no longer waits. |
| Individual before the species | The rule gives the answers on an individual no vote until the animal's species is Final ([UC-48](../use-cases/UC-48.md) E9, [D-286](../decisions.md#phase-2-requirements-september-to-november-2026)). They count then, so in an annotation batch the people who gave them fill places of that field, and nobody is asked again. |
| Before the rule arrives | An organisation's rule arrives with its founding record, and until then its batches have no limit ([D-1098](../decisions.md#design-points-fixed-before-the-code)). A field whose creation has not arrived, or whose deletion has, adds no place ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Marks of what arrived | A person's own computer ends her assignment, or takes a doubt that she handed on out of her review batch, before the record of that act arrives. The column `covered_sequences` therefore marks a completion that arrived with `completed`, and `held_field.period` marks an escalation that waits with `waiting`. |
| One name for the reaction | The reaction to takes declares one constant name, whichever limit and reader of roles judge them, so the same records give the same file everywhere. The name is new, so a file of an older version replays its takes once ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |

### What a take decides beyond the design

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Outside reads | `PeopleReads`, `MediaReads`, `TimeLimitReads`, `LocalStore` and `BatchLimits` are protocols with the signatures of `PeopleView.get_person`, `MediaView.total_size`, `TimeLimitView.get_escalation_days`, `LocalStore.free_bytes` and `LocalStore.read_disk`. Each is optional in `Annotation`, and an operation that needs a part without an adapter raises `NotImplementedError` naming it. |
| Person reading | `PersonReading` gets `status` and `roles_in_force`, the two fields that UC-01 E4 decides on. |
| Roles at a take | `PeopleView.get_person` reads the roles of the grants in the state Granted, as `roles_in_force` does, and raises `UnknownIdentifierError` for a person that the file lacks. The kernel's `role_grant_at` gives that state at the trusted time, so a specialist's role ends at her end date ([D-278](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Sequences of a batch | `BatchView.sequences_of` lists the sequences that a batch holds; the class diagrams lack it, and the planner added it on 18 November 2026. The take's own read of the batch runs the same statement, `HELD_SEQUENCES`, so the take and its media size agree on the sequences. `BatchView.sequences_ever_in` also lists the sequences that left the batch, so Media removes every file that a take brought (MA4 of the Media page). |
| Disk of the local store | `LocalStoreDisk` measures the folder `media` of the data folder, where Media's local store lies, so a take and `MediaStore.free_space` measure one disk, whose name, size and free space `read_disk` gives. `AnnotationLocalStore` joins that disk with `MessageTexts`, which drops a message's text from Annotation's file, and the core hands it to the service. |
| Limit of a batch | The consensus rule gives the number, and `ConsensusLimits` serves it through the port `BatchLimits`, as [the count of the places](#how-pacha-counts-the-places-of-a-batch) says. With no limit known, no take is refused for it. |
| Places in the limit | An assignment holds its place while it is Issued, Being worked or Complete, and a hand-back gives the place back. The answers of the person who left still count, so the sequences that she answered need one person fewer than the rest ([D-905](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Where the arrival lives | The column `covered_sequences` holds the covered sequences and the arrival of the take's record, as the lock's column does. A row with no arrival is a take that has not been judged. |
| A take that came first elsewhere | The handler deletes the rows of the later take. A person who finds no row for a take she made reads «another take came first». |
| Holder's standing at arrival | A take that its holder made herself needs the role of the batch's kind at its arrival, as [the rules of the author](#how-an-annotator-records-her-answers-sets-a-sequence-aside-and-ends-her-batch) say; `RolesOnArrival` reads it from the grants that had arrived by then. A take that the arrival check marks not counted loses its rows too. |
| Floor | The decision gives no unit, so 2 GB is 2 x 1024^3 bytes, and a disk below the floor has no room, whatever the batch needs. |
| Fields that left a person's work | A species that waits for the experts as «Especie sensible» is no work in an annotation batch ([D-944](../decisions.md#phase-2-requirements-september-to-november-2026)), and a field of her review batch that she escalated to nobody never returns to her work ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). The take and the offer read the same open fields, so they agree. |
| Signatures of `Batch` | `Batch` takes its `kind`. `Batch.take` and `Batch.assign` take the assignment's `identifier` and the trusted `issued_at`, since a domain class never reads the clock. |
| Signature of `BatchAssignment.create` | `BatchAssignment.create` takes `identifier`, `kind` and `covered_sequences`. |
| Scenarios | `tests/scenario_bindings/annotation/uc_01.py` runs E2, E4 and E7, and its played arrival check judges each example of E4 by its own change. The steps of the offer live in `offer_steps.py` beside it. |

## How the offer lists batches and recommends one

Eight queries of UC-01 read Annotation's own file and change nothing: `list_offered_batches`, `list_offered_review_batches`, `get_offer_counts`, `get_open_assignment`, `get_room_check`, `get_take_result`, `get_assignment` and `list_open_assignments`. A batch is on offer while it is Open, not held off the offer, covered by no live partition lock and held by fewer people than its limit. A person sees it when she holds the role of its kind and a field in it still waits for her ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)). The pure rules live in `annotation/offers.py`: the filters, the medians, the expected time, the match of an answer with a Final field, the recommendation, the order of the offer and the order of a batch's deployment codes ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). Each offer carries the codes of its deployments, because the screen names them (UC-01 main.2) and an annotator may not call `get_deployment`, whose detail holds the station's place ([D-355](../decisions.md#privacy-and-storage)). A code names a deployment without that place.

`list_offered_batches` lists the batches in the order of the recommendation, so the recommended batch is always first. A batch of rank 1 comes before one of rank 2, and a batch without a rank comes after every ranked one. Within one rank come the batches of the kind she answers best, once that kind is known, then the shorter expected duration, then the code. `offers.recommendation_rank` holds this comparison, and both the pick and the sort call it ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)).

Each offer also holds what the take screen shows of the batch. `asked_fields` names the fields that the batch asks her, those whose readers include one of her roles ([D-955](../decisions.md#privacy-and-storage)), in the order of `list_fields_to_answer`: each after the fields it depends on, and the others by name. The offer carries names because an annotator may call neither `get_observation_field` nor `list_observation_fields`. The offer leaves out a field whose record has not arrived on this computer. `duration_terms` holds the two products of the time estimate, one for the sequences left with proposals and one for the others. Each product gives her sequences left, the median time that multiplies them and whether the median is hers, which starts at 30 timed sequences of the kind ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)).

`get_room_check` names the disk of the local store's folder and gives its size and free space beside the room above the floor ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). The name is the drive on Windows, such as «C:», and the mount point on macOS and Linux, such as «/». The size, the free space and the room above the floor come from one reading of the system, so they agree.

The frames of the take screen show four things: the order of the batches, the asked fields, the medians and the disk. The core serves the four, and the catalog gains no operation, a point decided on 15 December 2026 that stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)). Task W3-FRAMES (#796) shows the fields, the medians and the disk on the screen, so that the screen follows its frames ([D-1117](../decisions.md#how-the-coding-runs)).

For example, an annotator with 31 timed sequences without proposals at a median of 50 seconds sees a batch with 24 such sequences left as 20 minutes of work. A batch of 88 sequences with proposals at her median of 44 seconds shows 3,872 seconds, about 1 hour 5 minutes. With the same priority on both, and too few answers on Final fields to rank day against night, PACHA recommends the first by the shortest time.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Time of a sequence | A sequence's time is the longest `time_taken` among one person's standing answers on it, since the answers of one sequence share its time on her screen. A kind that nobody has timed counts 0 seconds, and its term holds no median. |
| Sequences with proposals | A sequence carries a proposal when the model ran on it, as `SequenceFacts.confidence` tells. A blind batch carries none for her, and a batch counts as one with proposals when more than half of its sequences do (UC-01 V3.1). |
| Criterion that names the pick | Each criterion keeps the best batches of those left. The one named is the first that keeps exactly one of several batches; otherwise the shortest time names the pick, and the first code breaks a tie. |
| Kind she answers best | Her day score and her night score are each the share of her answers on Final fields of that kind that match what the field took ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). The kinds compare once she has 30 such answers of each, and equal scores leave the choice to the shortest time. |
| Answers that count | `annotation/kind_reads.py` reads her standing answers, Current and not discarded, one for each Final field. Of two on a field, her newest counted answer is read, or her newest while none counts ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Individual fields | Individual fields stay out of the score for now, as they stay out of the calibration, although [UC-01](../use-cases/UC-01.md) main.2 excepts no field and the individual that an annotator names is a vote ([D-286](../decisions.md#phase-2-requirements-september-to-november-2026)). No command lets an annotator name an individual yet (row E3 of [what the flows of UC-48 wait for](#how-an-expert-reads-the-next-animal-its-candidates-and-the-vote)), so the task that builds [UC-02](../use-cases/UC-02.md) V15 must count them. |
| Match of an answer | An answer matches when it names what the field took: the same value or number, or «not visible» or «unknown» as the field is Final. A field of several values needs every value it keeps and no other, leaving out a value that joined the list after she answered ([D-886](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Match of a species | A species answer meets the Final ranks at the coarser of the two ranks, as the calibration judges it ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). The genus Leopardus therefore matches a field Final as Leopardus tigrinus. |
| Day or night of a sequence | A sequence counts as a night sequence when more than half of its media with a known time were taken at night, the rule of a night batch (UC-01 V3.1), and one without a known time counts as a day sequence. The partition filters of UC-06 count exactly half as night. |
| People of a batch | `people_count` is the fewest people on any open sequence: the holders of assignments that cover it, plus the people who answered it. |
| Open assignment | An assignment shows in `get_open_assignment`, `list_open_assignments` and a review batch's holders only once its take counts, and until then a review batch shows its taker no field and takes no answer (UC-01 main.4, E9.1). A take that still waits may yet count, so `AssignmentStillOpen` refuses her a second list of its kind (UC-01 E1, [D-370](../decisions.md#records-and-trust)). |
| Take that never reached the store | [PACHA takes such a take back](synchronisation-and-membership.md#pacha-takes-back-an-act-that-never-reached-the-store), so the module drops its rows and offers her the batch again. |
| Take that a later exchange took back | `get_take_result` answers `AnotherTakeCameFirst`, because her take left no row. The window then says that another person's take came first, which is false (UC-01 E9.3), until task S-VERDICT (#558) builds `VerdictView.get_verdict`. |
| Take result | Her newest Issued or Being worked take of the batch answers: `Counted` with an arrival, `NeverReachedCloudStore` without one. No such take gives `AnotherTakeCameFirst`, as a take that lost on arrival does, so a take she completed earlier never answers for a new one (UC-01 E4, E8). |
| Review order and media | Review batches that nobody holds come first, then by code ([D-503](../decisions.md#phase-2-requirements-september-to-november-2026)). With `local_media_only`, the contract's helper `heldHere` keeps a batch that has media and whose `MediaView.local_size` equals its `total_size`, the form that [D-1120](../decisions.md#design-points-fixed-before-the-code) gives a name without a class. |
| Identifier that names nothing | `get_room_check` and `get_take_result` refuse an unknown batch, `get_assignment` an unknown assignment, and `list_open_assignments` a holder whom the people view lacks. Each raises the kernel's `UnknownIdentifierError`, which the local API answers with 404 ([Process boundaries](../architecture.md#process-boundaries)). |
| Other reads of a batch, and the person who acts | `_find_batch` raises the same error, so every operation that reads a batch by its identifier answers 404. The queries leave the person who acts to the enforcement point, which admits her by her roles in force ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Escalated to nobody | An expert who passes a field of her review batch to nobody is never offered it again, with or without the mark `needs_another_expert`, but a field that reached her by escalation stays with her ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026), UC-19 V4.2). The pass covers only the rows of the animals that her doubt names, so an animal doubted later is offered to her ([UC-16 V4](../use-cases/UC-16.md)). |
| The mark after a pass | The mark counts the experts active when the record that made PACHA judge arrived. A doubt, the end of a holding, and a record of a person or of an expert's grant set it again. |
| Nothing left to answer | A record that takes the last waiting field from an open review batch or escalation completes it at that record's arrival stamp (UC-16 V14.1, UC-19 E7.1, [D-343](../decisions.md#phase-2-requirements-september-to-november-2026), [D-690](../decisions.md#phase-2-requirements-september-to-november-2026), [D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). Her answer, give-back or escalation on also completes an escalation whose other fields no longer wait, but never her review batch, which ends by her choice (UC-16 V6). |
| A field that the holder showed | Such a field keeps her assignment open only while she is the only active expert ([UC-16 E9](../use-cases/UC-16.md), [D-1114](../decisions.md#how-the-coding-runs), reopenable). PACHA reads the experts at the arrival of the record that it follows, and only the shows that arrived, so every computer ends the same assignments ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| What a replacement leaves out | A coordinator who names another person on an escalation hands on the fields that still wait for its holder. A field that the holder showed stays out, even while she is the only active expert. |
| What a completion leaves as it is | No record completes a review batch or an escalation whose own record still waits, so every computer completes the same assignments ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). An assignment that the record's own act closed, as a give-back of every field does, keeps that state and its stamp (UC-19 E8.2). |
| A record or a counted answer to come | An answer that PACHA did not count leaves its field to the holder of the review batch or escalation. An escalation also stays open while one of its fields has no row yet, since records arrive in any order ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Reopened by an expert | A field that an expert's or a specialist's answer takes out of Final goes to the other experts until it is Final again (UC-19 E7.1, [D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). With no other expert active, the mark `needs_another_expert` lists it for the coordinators. |
| Need of a field answered per animal | A field answered per animal has one row per track, while `DoubtfulFieldNeed` names no track. The pair of sequence and field therefore shows the largest `answers_asked` among the rows that `DoubtRows.held_by` gives. |
| Deployments of a batch | The planner ruled on 3 December 2026 that each offer carries the codes of its deployments, read through `DeploymentView.get_code`, in an alphabetical order that ignores case and accents and breaks a tie by the code's own text. A deployment that a coordinator deleted keeps its code, so the offer never fails for want of it, and two deployments with one code list it twice. |
| Pending scenarios | Main and E9's case «among the first» stop at the media's arrival, which Media runs in the core (MA6 of [the Media design](media.md#when-media-reach-and-leave-a-computer)) and which this world of Annotation alone does not hold. E9's case «not there» stops at the words that tell her of the lost take (task S-VERDICT, #558), and V1 at the lead of 4.04 points, which needs the reliabilities that a calibration learns ([D-695](../decisions.md#phase-2-requirements-september-to-november-2026), [D-940](../decisions.md#consensus-and-review)). |

For example, Nadia, an annotator, has 40 answers on Final fields of day sequences, and 34 of them match, so her day score is 34 / 40 = 0.85. She has 32 such answers on night sequences, and 30 match, so her night score is 30 / 32 ≈ 0.94. Both counts reach 30, so among the batches of the highest priority PACHA recommends a night batch and names the kind she answers best. With 29 night answers, the kinds would not compare, and the shortest time would decide.

## How an annotator records her answers, sets a sequence aside and ends her batch

The commands `record_sequence_answers`, `set_aside_sequence`, `keep_partial_answer` and `end_batch` of [UC-02](../use-cases/UC-02.md) are built. Every answer is a record, and the state of a field is never stored ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives the records of each command:

| Command | Records of the act | Rows derived |
|---|---|---|
| `record_sequence_answers` | One `FieldOfASequence` per field that a track she answers lacks; one `Answer` per field of each track, with every value she chose; one `BehaviourSpan` per stretch; one `NotPublicMark` per medium where a track whose answer shows a person or a vehicle keeps a box that no waiting move or removal hides ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)); one `Message` per flag; the assignment's opening, the first time she works it | `field_of_a_sequence`, `observation`, `answer`, `observation_values`, `behaviour_span`, `not_public_mark`, `message`, `assignment` |
| `set_aside_sequence` | The assignment's opening, the first time; her partial work goes to `LocalWorkStore` only ([UC-02 V11.2](../use-cases/UC-02.md)) | `assignment` |
| `keep_partial_answer` | None; her partial work goes to `LocalWorkStore` only ([UC-02 E2](../use-cases/UC-02.md)) | None |
| `end_batch` | The assignment's completion, which makes it Complete | `assignment` |

The service checks the answer in the order of the sequence diagram, and each refusal writes nothing. The following table gives the checks:

| Check | Exception | Rule |
|---|---|---|
| The assignment is not Handed back, Reassigned or Cancelled, and its batch is not Cancelled. | `AssignmentNoLongerOpen` | UC-02 E4, E9, E13 |
| A membership of the sequence in the batch was never freed. | `SequenceNoLongerInBatch` | UC-02 E10 |
| The batch asks every field she answers, and her roles may answer it. | `FieldNoLongerAsked` | UC-02 E15, UC-43 V5 |
| Every track she answers has a value, not visible or a flag for each asked field that her roles may answer. | `FieldWithoutAnswer` | UC-02 E8, E15 |
| The computer has at least 500 MB free. | `NoRoomForAnswers` | UC-10 E7, [D-593](../decisions.md#phase-2-requirements-september-to-november-2026) |

An answer counts only when its record reaches the cloud store while her assignment is open ([D-370](../decisions.md#records-and-trust)) and she holds the role that the assignment needs. The author's computer keeps the answer at once, not counted. The handler judges the answer once, at its first handing with an arrival, from the rows of the earlier arrivals, so a replay in arrival order rebuilds the same rows ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). An answer that arrives after a hand-back or after its batch was cancelled stays not counted, with the reason «assignment closed» ([D-903](../decisions.md#phase-2-requirements-september-to-november-2026), UC-02 E9).

An answer weighs by the kind of its assignment, so the handler also checks who gave it. The arrival check knows a record's type and its author's roles, and only Annotation knows whose assignment the record names. A changed copy of PACHA could otherwise make an annotator's answer weigh as an expert's. The following table gives the rules, which the coding settled ([D-1114](../decisions.md#how-the-coding-runs)):

| Record | It counts when | Otherwise |
|---|---|---|
| An answer | Its author holds the assignment that it names. At its arrival she held a role that the assignment needs: annotator for an annotation, expert or specialist for a review or an escalation. | The answer stays not counted. Its reason is «role or access ended» when she lacked the role, and it has none in another person's assignment. |
| An expert's correction, which names no assignment ([How an expert corrects a Final field](#how-an-expert-corrects-a-final-field)) | At its arrival its author was an active expert, and no earlier answer of hers on the field counted. | The correction stays not counted, with the reason «role or access ended» for an expert whose role or access had ended, or «given after her answers closed». It has no reason, so nobody can count it, when its author had never been an expert (UC-10 E23) or when the arrival check refused an active expert's record, as after her key was revoked (UC-10 E18). |
| A person's own take | At its arrival she held the role of the batch's kind. A coordinator who names herself may also be a specialist on a review batch. | The file keeps no assignment, and the take fills no place. Her own computer also takes back the locks that it set on her answers while the take waited. |
| A change of an assignment: opened or completed | The holder signed it. | It changes neither moment, and one that the arrival check refused takes back none of the holder's. |
| An answer or a correction that names another person than its author | Never. The arrival check refuses it first. | The file keeps no row of it, so it locks nobody out of a field (UC-18 E5). |

The roles are those that counted at the arrival ([D-1091](../decisions.md#design-points-fixed-before-the-code)), so an answer that arrived before its author lost the role keeps counting. A record that waits shows on its author's computer until its arrival judges it ([D-577](../decisions.md#records-and-trust)). A refusal in this module writes no refused act and sends no notice. `decide_late_acts`, which S-LATE-ACTS (#1011) builds, lets a coordinator [count an act that arrived too late](synchronisation-and-membership.md#how-a-coordinator-counts-or-leaves-the-acts-that-arrived-too-late) (UC-10 E9.1), and her decision must lift the first three rules.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Identifier of a field | `field_identifier` derives it from the sequence, the observation field and the track, so two annotators who answer one track before an exchange share its fields (I-24 of the [domain model](../domain-model/annotation.md), [D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). Each `FieldOfASequence` record keeps an identifier of its own, since a reused one counts once and reaches the coordinators (UC-10 E17.2, [D-583](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Arrival of a field | `arrived_at` of `field_of_a_sequence` keeps the earliest counted arrival among the field's records, so if her file arrives at 10:05 and his at 10:20, every computer keeps 10:05 ([D-1091](../decisions.md#design-points-fixed-before-the-code)). A file that lands late may change that arrival or a verdict ([D-370](../decisions.md#records-and-trust)), so the replay that follows clears every field and rebuilds it from the records. |
| Counted answers on a refused field | A late file may refuse a field's record after other people answered the field. The first of their answers that counts gives the row its arrival, because every computer has that answer, so the field stays in a batch's sequences, the draw of the random check and the review batches ([D-370](../decisions.md#records-and-trust), [D-1085](../decisions.md#design-points-fixed-before-the-code)). |
| Refused field | The added column `refused` marks a field with a record that the arrival check refused ([D-370](../decisions.md#records-and-trust)). Until another record of the field or an answer to it counts, the next answer that she records, or that a join passes to the track, creates the field again under the same identifier. |
| Value text | `FieldAnswer.value` carries the identifier of a list value, or the decimal text of a number. A field that takes several values receives one field answer per value, and one `Answer` names them all ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Change of an assignment | The opening and the completion are `BatchAssignment` records that supersede the take and carry the whole assignment with its two moments. `AssignmentRecordHandler` derives the state Being worked or Complete, keeps a closing state, and takes back only the moment of a refused change. |
| Person or vehicle | An answer shows a person or a vehicle when a value's Camtrap DP term is `human` or `vehicle`. Each medium on which the track has a box gets its own mark, since a mark names one medium. |
| Ready doubt | A flag without words carries «No lo sé», the Spanish of the dictionary's ready text «I don't know». |
| Span instants | A span travels as offsets from the sequence's start, and its record keeps instants from the sequence's `captured_at`. |
| Parts of later tasks | A blank, a camera setup mark and a raised count raise `NotImplementedError`, because their records come with the boxes and tracks. An answer on the individual of a track raises it too, before the check of the fields left blank. |
| Individual of a track | `TrackAnswer` names her answer on the individual, and the contract takes its clauses from `record_individual_answer` ([D-1114](../decisions.md#how-the-coding-runs)). The individual belongs to the species that she answers on the same track, and A-INDIVIDUAL-RULE (#1012) writes the clauses. |
| Individual field of a batch | The contract counts her answer on the individual as the answer to the individual field: `FieldNoLongerAsked` fires when the batch no longer asks that field (UC-02 E15), and `FieldWithoutAnswer` finds the field answered (UC-02 V15.2). A-INDIVIDUAL-RULE (#1012) writes this part of both checks. |
| Individuals of several tracks in one save | The contract's check for `IndividualOnTwoTracks` leaves out each of her current answers that the same save replaces. She may therefore swap two individuals between two tracks, or move one to another track, in one save (UC-02 V10.3). |
| Kept answer of an earlier version | An answer that she set aside before this part existed opens with no individual, so an update loses none of her work (UC-02 E2, [D-1093](../decisions.md#design-points-fixed-before-the-code)). |
| Refused verdict | An answer that the arrival check refuses keeps no reason, since the verdict carries none. A correction keeps one when its author's expert role or access had ended, which Annotation reads by itself (UC-18 E6). |
| Signatures | `Assignment.open`, `BatchAssignment.complete` and `answer_field` take the trusted time; `answer_field` takes every field answer of one field, `asks_every_field_of` and `leaves_asked_field_blank` take her roles, and `_find_field_of` takes the track. `Answer.create` takes `field_answers`, `comment` and `time_taken` in place of `answer_kind` and `field_answer`, and lacks `named_individual`, `picked_views` and `accepted_proposals`, which `record_individual_answer` and `accept_proposals` add back. |
| Track of an answer | The class diagram's query `trackId()` is the attribute `Answer.track`, which step 3 of `get_track_answered_with_individual` reads. A method that returns a stored attribute guards no rule (C9 of [D-1066](../decisions.md#rules-of-the-code)). |
| Unreadable body | Each handler reads the keys of its record's body through a strict Pydantic model. A body without them, or with a time that cannot be read, changes no row and holds back no record behind it, as in the Field register ([D-370](../decisions.md#records-and-trust)). |
| Scenarios | Flows V2 and V3 of UC-02 call only `record_sequence_answers`, and both pass. V3 runs through `tests/scenario_bindings/annotation/uc_02_ranks.py`. |

### How PACHA keeps the answer that she has not saved

The command `keep_partial_answer` keeps the answers that an annotator has given so far on the open sequence. The window is to call the command after each of her changes (task W5-ASIDE, #628), so a power cut loses at most the last one ([UC-02](../use-cases/UC-02.md) E2, [D-577](../decisions.md#records-and-trust)). The command writes no record, because an answer counts only once she saves it ([D-1050](../decisions.md#technology-of-the-modules)). Her work stays on her computer, in the table `unsaved_answer` of Annotation's file, in place of the work kept before it. The columns `left_open_in` and `left_open_at` tell the two kinds of unsaved work apart: a sequence that she left open carries its assignment and the time of her last change, and a sequence that she set aside carries neither.

The next session gives the sequence that she left open first, with her answers in its tracks, so she goes on where she stopped. For example, she labels one of three Andean guans in a clip, and the power goes off. PACHA opens again on that clip with the label in place, although the model is less sure of another sequence.

The planner added the command to the catalog, and the code decides the following points that its contract leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| What ends it | `record_sequence_answers` drops the kept work once her records are on the disk, so an interruption between the two loses nothing. `set_aside_sequence` empties both columns, and the sequence returns at the end of the batch ([UC-02](../use-cases/UC-02.md) V11). |
| Several sequences | Two sequences hold unsaved work after she leaves one half-done to correct an earlier answer ([UC-02](../use-cases/UC-02.md) V10). `get_next_sequence` gives the sequences left open before any other, the one she changed last first. |
| A sequence that she already answered | An accepted proposal saves an answer at once ([UC-02](../use-cases/UC-02.md) V5), and a correction follows a saved answer (V10). A sequence left open comes back first in both cases, and her home counts it among those left ([UC-51](../use-cases/UC-51.md)). |
| A sequence whose asked fields are all Final | The sequence comes back only if she had answered it, because saving a correction may open a field again ([UC-02](../use-cases/UC-02.md) V10.4). The rest of her work after an accepted value comes back by the same rule, although [UC-02](../use-cases/UC-02.md) V19 drops her unsaved work once other people's answers complete the sequence. |
| An answered sequence that she sets aside or sends to repair | The sequence does not come back, against [UC-02](../use-cases/UC-02.md) V11.2 and E1.2, because both acts keep her work as set aside and only work left open keeps an answered sequence waiting. The planner still has to decide the two cases together, an [open point of the screen](../screens/annotate-with-proposals.md#open-points). |
| Repair | A sequence that went to repair with unsaved work on it returns at the end of the batch ([UC-02](../use-cases/UC-02.md) E1.2), except an answered one that she sent there herself. Once she changes the sequence after its return, the sequence counts as left open and comes first. |
| A closed assignment | The command refuses her work with `AssignmentNoLongerOpen`, and the work she left open is lost ([UC-02](../use-cases/UC-02.md) E4, E9 and E13). The kept row names its assignment, so the lost work stays out when she takes the same batch again. |
| An assignment that a freeing completes | The freeing reads the records alone ([UC-02](../use-cases/UC-02.md) E10), so it completes her assignment while her computer holds work open on a sequence that she answered. `get_next_sequence` then still gives that sequence, and the notice counts it as left, although nothing should be left on a Complete assignment ([UC-02](../use-cases/UC-02.md) V19.1, V10.5). |
| A sequence that her batch freed as complete | Only a batch whose [asked fields changed](#how-open-batches-follow-their-fields) frees such a sequence. Her unsaved correction then stays in the file and no query gives it back, against [UC-02](../use-cases/UC-02.md) E2.1. |
| Another computer | The work left open on this computer comes first, also after she saved a fuller answer on another computer ([UC-02](../use-cases/UC-02.md) E12). The screen then shows the older work, and saving it supersedes the fuller answer. |
| A wrong clock | The time of her last change decides only whether she changed a sequence after its return from repair. A computer whose clock runs behind may therefore give such a sequence last, and it loses no work ([D-371](../decisions.md#records-and-trust)). |
| A full cloud store | The command runs while the store is full or refuses writes, because it writes no record ([acts of a full store](synchronisation-and-membership.md#a-refusing-or-full-store-decides-each-act), [D-594](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Hand-back | `get_hand_back_preview` names the sequence that she changed last as the open one. The other sequences left open come first among those set aside, since a hand-back loses the work on each ([D-483](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The time on screen | The kept answer carries the time that the sequence was on her screen, and an interruption adds nothing to it. `SequenceToAnswer` has no field for that time, nor for her comment, her blank mark or her raised counts, so the window reads back only her answers on tracks. |
| The word «recovered» | No field of `SequenceToAnswer` says that PACHA recovered work. The window can tell, because the tracks carry answers of hers that `get_current_answer` does not give. |

## How a field becomes Final

The subscriber derives the state of each field of a sequence, Unannotated, Open or Final, from its counted answers, and stores the state only in the read model ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). The subscriber judges a field when a record creates it, when one of its answers arrives, when a doubt flags one of them, and when a version of the rule arrives, which judges every field of its organisation ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). `pacha.annotation.consensus.rule` holds the vote, `pacha.annotation.consensus.judgement` turns it into the field's state as a pure function, and `FieldJudge` in `pacha.annotation.consensus.field_states` runs it after the handlers of `FieldOfASequence`, `Answer`, `Message`, `FoundingRecord` and `ConsensusRule`. The rule takes the following steps:

1. Each person's newest counted answer is current, and it supersedes each earlier answer of hers, counted or not ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026)). Newer means written later, so an answer written offline and received last stays the older one ([UC-02](../use-cases/UC-02.md) E12). The arrival order that every computer shares breaks a tie ([D-1091](../decisions.md#design-points-fixed-before-the-code)).
2. Each current answer with a value adds the log-odds of its author's reliability to its option, in whole millionths of a point. An annotator at 0.80 adds 1.386294 points, and an expert or a specialist at 0.97 adds 3.476099 ([D-272](../decisions.md#consensus-and-review), [D-1044](../decisions.md#technology-of-the-modules)). The Rust loop adds the points and the people of each option ([D-1046](../decisions.md#technology-of-the-modules)). An answer that an annotator's first box opened names no value yet, so it gives no vote ([UC-02](../use-cases/UC-02.md) V7.4). Not visible is an option of its own, and so is an expert's unknown ([D-564](../decisions.md#phase-2-requirements-september-to-november-2026), [D-748](../decisions.md#phase-2-requirements-september-to-november-2026)).
3. The field becomes Final when the leading option leads the next one by the target, 2.944439 points at 0.95, and at least three people agree, an expert counting as two ([D-691](../decisions.md#phase-2-requirements-september-to-november-2026)).
4. A flag holds the field Open until an expert or a specialist gives an answer that no doubt flags, so an expert's own flag waits for another expert ([D-246](../decisions.md#phase-2-requirements-september-to-november-2026), [D-914](../decisions.md#phase-2-requirements-september-to-november-2026)). An annotator's unknown holds the field as a flag does ([D-564](../decisions.md#phase-2-requirements-september-to-november-2026)). A held field still needs at least that one answer. She withdraws her flag by answering again without it, which supersedes the flagged answer, so a flag holds the field only while its answer is current ([D-245](../decisions.md#phase-2-requirements-september-to-november-2026)).
5. An expert's answer that disagrees with a Final field lowers its lead. The field reopens when the lead falls under the target, and stays Final with her answer counted while the rule is still met ([D-184](../decisions.md#phase-2-requirements-september-to-november-2026), [D-996](../decisions.md#phase-2-requirements-september-to-november-2026)).
6. A field that is not Final and holds current answers of five annotators waits for the experts with the reason «answers disagree», and no annotation batch asks it ([UC-06 V5](../use-cases/UC-06.md), [D-692](../decisions.md#phase-2-requirements-september-to-november-2026), [D-986](../decisions.md#phase-2-requirements-september-to-november-2026)). Five is the default of the rule's answers before the experts, and with no expert on hand the field stays with the annotators ([D-947](../decisions.md#phase-2-requirements-september-to-november-2026)).

The following table follows one invented species field as its answers arrive under the default rule:

| Answers that arrived | Points by option | Lead | People on the leader | State | Answers still needed |
|---|---|---|---|---|---|
| Annotator A: deer | deer 1.386294 | 1.386294 | 1 | Open | 2 |
| Annotator B: deer | deer 2.772588 | 2.772588 | 2 | Open | 1 |
| Annotator C: goat | deer 2.772588, goat 1.386294 | 1.386294 | 2 | Open | 2 |
| Annotators D and E: deer | deer 5.545176, goat 1.386294 | 4.158882 | 4 | Final | 0 |
| An expert: goat | deer 5.545176, goat 4.862393 | 0.682783 | 4 | Open | 2 |
| Annotators F and G: deer | deer 8.317764, goat 4.862393 | 3.455371 | 6 | Final | 0 |

Answers still needed counts the agreeing annotators that would reach both the target and the three people. After annotator C, the lead misses 1.558145 points, which takes two more annotators. The other kinds of field vote as follows:

| Field | How it votes | Decision |
|---|---|---|
| A count taken from the tracks | Each number is an option, so two counts agree only when they are equal; a Final count keeps its number in `final_number`. | [D-693](../decisions.md#phase-2-requirements-september-to-november-2026) |
| A count raised by hand | A count raised by hand agrees within a tenth of the weighted median, never less than one animal, and a count from the tracks beside it only when it equals the median. A Final count keeps the agreeing counts' own weighted median. | [D-693](../decisions.md#phase-2-requirements-september-to-november-2026) |
| A field that takes several values | Each value is voted on its own, and only by the answers given after it joined the list: each votes present if it names the value and absent if not. A value takes part only once such an answer names it, so its addition reopens no Final field, and the field is Final when every value that takes part meets the rule. | [D-688](../decisions.md#phase-2-requirements-september-to-november-2026), [D-886](../decisions.md#phase-2-requirements-september-to-november-2026) |

The following cases change what the rule demands of the leading option:

| Case | What the rule demands | Decision |
|---|---|---|
| A species field where any current answer names a sensitive species | The sensitive target, 4.184591 points at 0.985, with two experts or one expert beside two annotators among those who agree. A specialist counts as an expert, and both numbers are parameters. | [D-741](../decisions.md#consensus-and-review), [D-786](../decisions.md#phase-2-requirements-september-to-november-2026), [D-948](../decisions.md#phase-2-requirements-september-to-november-2026) |
| A blank | A blank answer adds half an animal answer's points, and the detector's «nothing found» adds its fixed 1.39; four people must answer blank. An answer that reports an animal, or a box of the detector, holds a leading blank until an expert answers. | [D-277](../decisions.md#consensus-and-review), [D-978](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1008](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Not visible | An option of its own, so three annotators make the field Final as not visible. | [D-564](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Unknown | An annotator's unknown holds the field as a flag does. An expert's or a specialist's unknown is a vote, so two such unknowns make the field Final as unknown. | [D-270](../decisions.md#phase-2-requirements-september-to-november-2026), [D-564](../decisions.md#phase-2-requirements-september-to-november-2026), [D-748](../decisions.md#phase-2-requirements-september-to-november-2026) |
| No active expert when an answer arrives | The expert of a flag is waived, and so are a sensitive species' experts when no specialist is active either; the field then needs the sensitive target alone, and a flagged blank keeps its own weights and minimum. A field made Final this way stays Final until an expert answers it. | [D-273](../decisions.md#phase-2-requirements-september-to-november-2026), [D-947](../decisions.md#phase-2-requirements-september-to-november-2026) |

For example, before an organisation's first expert joins, four annotators who answer «mountain tapir» on a flagged species field lead by 5.545176 points and make it Final under the waiver. Three annotators reach only 4.158882 of the 4.184591 it needs. Beside the state, the subscriber writes four columns of the field's row: `names_sensitive_species`, `disputed_blank` for a blank that an animal answer or a detector's box disputed after it became Final, `final_under_waiver`, and `needs_another_expert` while the field waits for an expert and no expert on hand may answer it ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)).

A sensitive species that went to the experts needs another expert while the only expert's agreement leaves its field Open ([UC-07](../use-cases/UC-07.md) V3, [D-944](../decisions.md#phase-2-requirements-september-to-november-2026)). For example, two annotators answer «mountain tapir», two answer «deer», and the only expert agrees on the tapir. The lead of 3.476099 points misses the 4.184591, so the field joins the coordinators' list. One more annotator who answers tapir still makes the field Final ([D-741](../decisions.md#consensus-and-review)).

Beside the answers still needed, the judgement counts the people that a field takes if every next answer agrees with its leader: `more_annotators` for an annotation batch and `more_experts` for a review batch ([D-541](../decisions.md#phase-2-requirements-september-to-november-2026), [D-545](../decisions.md#phase-2-requirements-september-to-november-2026)). Each further person counts at her role's starting reliability in the rule in force ([UC-37](../use-cases/UC-37.md)). A Final field takes nobody, and a field that is not Final takes at least one expert. A field with no answer takes the people of an ordinary species, the outcome that needs the fewest ([UC-07](../use-cases/UC-07.md) step 2). `FieldStates.unanswered` judges such a field when a batch asks it before its row exists.

The following fields take no annotator, since each waits for an expert's answer:

- a field that a flag, an annotator's unknown, an answer coarser than the accepted rank or a disputed blank holds ([D-246](../decisions.md#phase-2-requirements-september-to-november-2026), [D-564](../decisions.md#phase-2-requirements-september-to-november-2026));
- a field that is not Final although as many annotators have answered it as the rule asks before the experts, while an expert is on hand ([D-986](../decisions.md#phase-2-requirements-september-to-november-2026));
- a field whose leader is an expert's unknown ([D-914](../decisions.md#phase-2-requirements-september-to-november-2026));
- a sensitive species' species field whose experts are not waived ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026)), once as many annotators as the rule asks beside one expert agree and no expert agrees on the leader, which sends the field to the experts ([D-944](../decisions.md#phase-2-requirements-september-to-november-2026)).

When no expert is active, the rule waives the expert of a flag or of an annotator's unknown, and a sensitive species' experts when no specialist is active either ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026)). None of these fields then waits for an expert: annotators count toward the stricter lead of 4.184591. With no expert or specialist on hand, a flagged «deer» takes four annotators and two experts, and two agreeing «jaguar» answers take two annotators and one expert.

For example, a species field with no answer takes three annotators, whose 4.158882 points pass the target of 2.944439, or two experts. Once an annotator names «jaguar», a sensitive species, the field takes one more annotator and then goes to the experts ([D-944](../decisions.md#phase-2-requirements-september-to-november-2026)). One expert who agrees beside those two annotators makes it Final, since 2.772588 + 3.476099 = 6.248687 points pass the sensitive target of 4.184591. A review batch alone would take two experts for the field with one «jaguar», because the rule asks two experts where fewer than two annotators agree ([D-741](../decisions.md#consensus-and-review)). Where two annotators name «jaguar» and two «deer», the field goes to the experts with a lead of 0 and takes no annotator. One expert's 3.476099 points fall short of 4.184591 there, so its review batch takes two experts ([UC-07](../use-cases/UC-07.md) V3).

The values that a Final field took lie in the table `field_of_a_sequence_final_values`, one row per field and value, which the conceptual model derives as the association `finalValues` (A84). The subscriber writes them in the transaction that writes the field's state, and a field that leaves Final loses them, as after an expert's answer that disagrees ([D-184](../decisions.md#phase-2-requirements-september-to-november-2026)). A field of one value keeps that value, and a field that takes several keeps each value that its vote found present ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). A count keeps its number in `final_number` and no row, and a field Final as not visible or unknown keeps none. The following row is the species field of this section's first table, once annotators D and E make it Final:

| `field_of_a_sequence` | `field_value` |
|---|---|
| `6f1c…a2`, the species field of the deer's track | `b04e…17`, «deer» |

The rows are derived, so a replay of the records in arrival order gives every computer the same rows (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following reads take these values, since the rule exists once and no reader may repeat the vote ([D-1046](../decisions.md#technology-of-the-modules)). The code has the first three, and the filter waits for its task:

- the kind of sequence that a person answers best ([UC-01](../use-cases/UC-01.md) main.2);
- the species that a survey's Final fields name, which the Field register's `get_survey` and `get_survey_by_name` read through `AnswerView.species_at_final` of the shared kernel;
- the export of the observations ([UC-11](../use-cases/UC-11.md) main.1);
- the filter that keeps the sequences whose species is Final with a given value.

A sequence is complete once every field its batch asks is Final ([D-269](../decisions.md#consensus-and-review)). A batch whose every sequence is complete has nothing left for a new annotator, so `take_batch` refuses her with `BatchNothingLeftForHolder` (UC-01 E2). The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Role of an answer | The answer keeps, at its arrival, the role of the work it was made in: an annotation assignment gives the annotator's role, and a review assignment the expert's, since an answer counts there only from an expert or a specialist who holds it ([D-914](../decisions.md#phase-2-requirements-september-to-november-2026)). An escalated answer takes the role of its holder's grant in force when it arrives, the expert's when she holds both and none when she holds neither ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026), [D-371](../decisions.md#records-and-trust)). |
| Newer answer | Only a counted answer supersedes, and it supersedes the answers she wrote earlier whether they count or not. A newer answer that does not count replaces nothing, and a waiting answer stays Current until it arrives. |
| Rule in force | The version that rules the organisation at each arrival (A204), read with every earlier version and its arrival ([D-1095](../decisions.md#design-points-fixed-before-the-code)). A field whose organisation has no rule yet waits, and the founding's rule judges it on arrival. |
| Reliability | An answer counts at its author's figure in the calibration in force: her figure for the group of the species she named, or for the field ([D-715](../decisions.md#phase-2-requirements-september-to-november-2026)). Without a figure it counts at her role's starting reliability in the rule version in force, before and after any calibration ([D-695](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Raised count | No record marks a count raised by hand yet, since `record_sequence_answers` refuses raised counts, so every count votes as one taken from the tracks. |
| Counts of both kinds | [D-693](../decisions.md#phase-2-requirements-september-to-november-2026) gives no rule when one field holds counts of both kinds. A count from the tracks keeps its exact match there, so it agrees only when it equals the weighted median of every count. |
| Rounding | The log-odds runs in decimal arithmetic at 40 digits and rounds half to even, so no computer's floating point decides a point ([D-1044](../decisions.md#technology-of-the-modules)). |
| Experts on hand | Each answer counts, through Synchronisation and membership's people view, the grants and removals whose records arrived before its own ([D-1091](../decisions.md#design-points-fixed-before-the-code)); that module's subscriber handles each record first, so their rows are in place. A grant made at 10:00 whose record arrives at 12:00 therefore changes no answer that arrived at 11:00, and the newest answer's reading decides the waiver and who may still answer. |
| Deleted expert | The people view reads the person and the deletion from their records, which outlive the person's row as the grants do ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). A deleted expert therefore still counts for each answer that arrived before the record of the deletion, on a computer that replays too. |
| Ground of the waiver | A field stands Final under the waiver from the latest arrival at which the answers that had arrived met the waived rule, until an expert's or a specialist's answer arrives. Each arrival reads the version in force at it, and neither a version's nor a merge's arrival ends a ground, as [How a coordinator changes the consensus rule](#how-a-coordinator-changes-the-consensus-rule) and [How an expert names an individual and merges two](#how-an-expert-names-an-individual-and-merges-two) explain. |
| Scope of the waiver | A flag, an annotator's unknown and the experts of a sensitive species; never the hold of a disputed blank, since [D-277](../decisions.md#consensus-and-review) frees a blank of the expert and UC-37 step 1 lists only the other two. A waived flag asks a blank for 4.184591 points from blanks of 0.693147 each, so seven annotators make it Final; a disputed blank waits for an expert even where the organisation has none. |
| Disputed blank | An expert's answer ends its hold, as it ends a flag's ([D-246](../decisions.md#phase-2-requirements-september-to-november-2026)). A blank that is Final when the first animal answer or detector's box arrives stays Final, disputed, until an expert answers ([D-247](../decisions.md#phase-2-requirements-september-to-november-2026)); a blank that another answer reopened first stays Open. |
| Not visible beside several values or a number | The design does not say how not visible meets the value-by-value vote of [D-688](../decisions.md#phase-2-requirements-september-to-november-2026). The kinds of answer vote first, values against not visible, and that vote must meet the rule as each value's vote does; three «Camina» beside two not visible therefore stay Open at a lead of 1.386294. |
| Values of a blank | The list's value whose Camtrap DP term is blank answers blank, and the value whose term is animal reports an animal; the blank's minimum counts an expert as two, as the general minimum does. |
| Detector's vote | A box of the detector disputes a blank from the arrival of the observation it belongs to. No record writes a detected box yet, and none says that the detector ran and found nothing, so the boxes and the 1.39 points wait for Models and datasets. |
| Sensitive species | The values of the field's list whose `species.sensitive` is set, as the version in force marks them ([D-696](../decisions.md#consensus-and-review)). The fields that depend on an animal's species, by default its count, sex and life stage, ask the sensitive target while an answer on the species names one ([D-727](../decisions.md#phase-2-requirements-september-to-november-2026), [D-948](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Individual of a sensitive species | The individual field asks the sensitive target once the animal's species field is Final on a species marked sensitive ([D-727](../decisions.md#phase-2-requirements-september-to-november-2026)), and the rule page of [UC-37](../use-cases/UC-37.md) shows that target for it. The mix of experts of [D-741](../decisions.md#consensus-and-review) belongs to the species field alone. |
| Answers still needed | For a sensitive species' species field, the fewer of the two mixes that [D-741](../decisions.md#consensus-and-review) allows, enough experts or one expert beside enough annotators, as [UC-16](../use-cases/UC-16.md) main.2 shows. Every other field counts the agreeing annotators, as before. |
| Mixes of answers | The judgement also lists each mix of further experts and annotators that makes the field Final: annotators alone or experts alone, or for a sensitive species' species field the two mixes of [D-741](../decisions.md#consensus-and-review). A flagged field takes experts alone, since no annotator ends the hold ([D-246](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Where the values lie | The class diagram derives A84 and keeps no row of it. The planner's ruling of 26 November 2026 keeps the values in a table that only the rule's subscriber writes and that a replay rebuilds ([D-1114](../decisions.md#how-the-coding-runs)). |
| Fields that leave Final | `FieldJudge` compares the state of each field that a record touches before and after it. `Reopenings` keeps one row of `reopened_field` for each field that left Final, with the authors of its counted answers, which the [Desktop shell](desktop-shell.md) tells ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Values of a field that stands Final | A field Final under the waiver or as a disputed blank keeps the values of the arrival that made it Final, as it keeps its kind and its number ([D-247](../decisions.md#phase-2-requirements-september-to-november-2026), [D-947](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Values ahead | A field that is not Final keeps each value that its vote puts ahead in `field_of_a_sequence_values_ahead`, and a count keeps its number ahead in `number_ahead`. An export takes them at the second and third evidence levels: Final fields with the fields an expert answered, and every human answer ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026); the planner's ruling of 3 December 2026 under [D-1114](../decisions.md#how-the-coding-runs)). |
| Values ahead of a held field | A field that a flag holds keeps its leader ahead, since the flag takes away only the flagged answer's vote ([D-292](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| What stays out | A tie keeps nothing ahead, and a field that takes several values leaves out only its tied value ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). A tie between values and not visible leaves the whole field out, and so do a leading not visible or unknown and a Final field, which keeps its final values instead. |

mutmut scores only this package in Annotation, as the test strategy scores the consensus rule ([D-1119](../decisions.md#rules-of-the-code)).

## How a rank of a species field becomes Final

A species answer counts at its own rank and at every rank above it, never below ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). A person who answers the genus Leopardus therefore supports Leopardus, Felidae and Carnivora, and says nothing about the species. The vote asks each rank separately, and each rank becomes Final on its own ([D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). The settled rank is the finest rank that is Final.

A coordinator accepts a rank for each species group in a version of the consensus rule ([D-294](../decisions.md#phase-2-requirements-september-to-november-2026), [UC-37](../use-cases/UC-37.md)). The field becomes Final once its settled rank is the accepted rank or a finer one, and its sequence can then be complete ([D-269](../decisions.md#consensus-and-review)). Until then the field stays Open, although some of its ranks are already Final.

The following table follows one invented track under the default rule. An annotator adds 1.386294 points and an expert 3.476099, and a rank needs a lead of 2.944439 and three people:

| Answers that arrived | Vote at the species | Vote at the genus | Field when the group needs its species | Field when the group accepts the genus |
|---|---|---|---|---|
| Annotators A and B: Leopardus tigrinus | tigrinus leads by 2.772588 with 2 people, Open | Leopardus leads by 2.772588 with 2 people, Open | Open | Open |
| Annotator C: Leopardus wiedii | tigrinus leads by 1.386294, Open | Leopardus leads by 4.158882 with 3 people, Final | Open, in the review queue because the answers disagree | Final as Leopardus |
| Annotator D: the genus Leopardus | tigrinus leads by 1.386294 and waits for an expert, Open | Leopardus leads by 5.545176, Final | Open, in the review queue as after a flag | Final as Leopardus |
| An expert: Leopardus tigrinus | tigrinus leads by 4.862393 with 4 people, Final | Leopardus leads by 9.021275, Final | Final as Leopardus tigrinus | Final as Leopardus tigrinus |

`consensus/taxa.py` names the taxon of each value at each rank, `consensus/ranks.py` holds the five votes and `consensus/species_list.py` reads the list. The Rust vote adds the points of every rank, so no second copy of the count exists ([D-1046](../decisions.md#technology-of-the-modules)). The two tables that the ranks add are the following:

| Table | What it keeps | Example |
|---|---|---|
| `field_of_a_sequence_final_ranks` | One row for each rank at which a field is Final: the taxon, and the list's value of that taxon when the list has one. | «genus», «genus leopardus» and the value «Leopardus» |
| `species_taxonomic_group` | The group of each rank that a species' row names (A196), from the species' record. `species.taxonomic_group` keeps the finest one. | Leopardus tigrinus, «family», the group Felidae |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| The group that gives the accepted rank | A field takes the accepted rank of the one species group that holds every value named by the answers that agree at its settled rank. When no single group holds them, or the version gives the group no rank, PACHA asks until the species is Final (the arbiter's ruling of 22 December 2026, [D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Species groups | `species."group"` names the group in which the version in force places a species. The value of a species in no group takes no accepted rank, so its field needs the species until [a coordinator places it](#how-a-coordinator-changes-the-consensus-rule). |
| Ranks above a Final rank | Every rank above a Final rank is Final with the taxon that holds it, because ranks nest ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). Five tigrinus against two concolor and two yagouaroundi make the genus Leopardus Final with the species, although the genus alone leads by one answer. |
| A coarser answer against the leader | An answer that names another taxon counts against the leader at the finer ranks too. Three tigrinus beside one genus Puma lead by 2.772588 at the species, so the species stays Open. |
| A coarser answer that agrees | The genus of the leader adds no points at the species and takes none away. |
| A species without a family | The answer stands under its genus at the family and above, so two species of that genus stand together there. Such a rank becomes Final only through answers whose species the list places in it ([UC-43](../use-cases/UC-43.md) V2). |
| Sensitive species | A field where a current answer names a sensitive species asks the strict demand at every rank ([D-948](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Two annotators outvoted by another genus | Two annotators who agree keep a sensitive species' field with the experts even when another genus leads, and the field takes no annotator meanwhile ([D-944](../decisions.md#phase-2-requirements-september-to-november-2026)). Two who agree on the genus Leopardus, which is enough for a small cat, still agree when three others name three species of Puma. |
| The finer rank sent to the experts | An answer coarser than the accepted rank of its own group holds the finer ranks as a flag does, with the reason «flag», whatever the other answers name ([UC-02](../use-cases/UC-02.md) V3, [UC-06](../use-cases/UC-06.md) V5). `answer.flagged` stays 0, and the reads show the ready doubt «No lo sé» beside the answer without recording one. |
| The end of that hold | An expert's or a specialist's answer without a flag ends the hold of the ranks she speaks at. An expert who also names only the genus leaves the species waiting for another expert ([D-914](../decisions.md#phase-2-requirements-september-to-november-2026), [D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A genus Final over two species | The species goes to the experts with the reason «answers disagree» while only a coarser rank than PACHA asks is Final ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026), [D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). The rule demands no expert there, so two annotators who agree on the leader may still make the species Final. |
| Answers that disagree | The answers to a species field agree when one rank is enough for every answer at that rank or a finer one, and no two of all the answers differ there; otherwise they disagree (the arbiter's ruling of 22 December 2026, [UC-37](../use-cases/UC-37.md) step 1). A rank is enough when one species group holds those answers and accepts that rank or a coarser one, and the species is always enough ([D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Where two answers differ | Two answers meet at the rank tried or, where one of the two names only a coarser rank, at that rank, and they differ when they name different taxa there. PACHA tries every rank, so two species agree through a genus that is enough for both, also where the list gives one of them no family ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Answers that name no taxon | Not visible and unknown name no taxon, so they disagree with no animal, and a flagged answer gives no vote ([D-292](../decisions.md#phase-2-requirements-september-to-november-2026)). None of the three changes whether the other answers disagree. |
| A genus Final with no disagreement | When the answers name the genus alone, or one species of it, nobody disagrees, and the species goes to the experts with the reason «flag» ([UC-02](../use-cases/UC-02.md) V3). Where the genus is enough in its own group, a species that disagrees later turns the reason into «answers disagree» only while a coarser rank than PACHA asks is Final (the arbiter's ruling of 22 December 2026, [UC-06](../use-cases/UC-06.md) V5). |
| A complete answer | An answer is complete when its own group accepts its rank ([UC-02](../use-cases/UC-02.md) V3). A complete genus sends its species to the experts only beside another answer for that genus or for one of its species, where no single group holds the two, whichever animal leads (the arbiter's ruling of 22 December 2026, [D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The wait of a corrected answer | Three causes send the finer rank of a species to the experts, each with a wait of its own: answers that disagree, an answer that carries a flag or is coarser than its own group accepts, and a complete answer that leaves the species open (the arbiter's ruling of 22 December 2026, [UC-06](../use-cases/UC-06.md) V5). With no active expert, one annotator corrects a complete genus Puma to a flagged tigrinus beside two tigrinus; no rank is Final any more, so the flag begins no wait and the field leaves the queue. |
| What an Open field shows | The lead, the answers still needed and the options come from the coarsest rank that would make the field Final, which is finer than any Final rank. The value ahead comes from the finest rank whose leader the list holds, and it always agrees with the finest Final taxon ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026), [D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Coarser answers that disagree | The species that the next answers name starts behind the answers for the other genus. With the genera Leopardus and Puma answered once each and no active expert, the field needs five more answers: four for tigrinus lead by 4.158882, below the 4.18 that the waiver asks. |
| A count that is too high | The count follows the leader of the rank asked, so another animal may need fewer answers. Where only the big cats accept their genus and no expert is active, one genus Leopardus beside one Puma yagouaroundi shows four answers, although three more for yagouaroundi are enough. |
| A count that is too low | A species that the list places in no family and no group may take one answer more than the count says. Where the small cats accept their family and Leopardus wiedii has neither, the genus Leopardus, tigrinus, wiedii and not visible show two answers, and the field needs three. |
| A species ahead outside the Final genus | One expert answers Leopardus tigrinus, and five annotators split between Puma concolor, Puma yagouaroundi and the genus Puma. Tigrinus leads the species, the genus Puma is Final, and the value ahead is Puma ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A species made Final under the waiver | The species stays Final until an expert or a specialist answers, even when a later answer finds only its genus Final ([D-947](../decisions.md#phase-2-requirements-september-to-november-2026)). The waiver counts as needed whenever the field would be Final only at a coarser rank without it. |
| What a Final field keeps | `field_of_a_sequence_final_values` keeps the value of the settled rank alone, since its readers take one species for each field. The other Final ranks lie in `field_of_a_sequence_final_ranks`. |
| What an export does not read yet | An export of the Final fields reads `field_of_a_sequence_final_values`, so it writes no genus for a field Open under a Final genus, nor for a genus that the list lacks. [D-293](../decisions.md#phase-2-requirements-september-to-november-2026) asks for that genus, `field_of_a_sequence_final_ranks` holds it, and the planner has still to give the read a task of Publication and analysis. |
| A genus that the list lacks | Two species may make their genus Final while the list holds no value for it. The field is then Final with no value, so the audit lists no disagreement on it and an export writes no species for it. |
| A genus added or deleted later | The arrival of a genus' record, or of its deletion, judges again the fields that are Final at the genus. Every computer then keeps the same value of the list, or none (QA-4). |
| A family that arrives after its species | The records of one act arrive in any order ([D-1091](../decisions.md#design-points-fixed-before-the-code)), so the family's identifier stands for its name until its record arrives. The arrival judges the fields of its species again. |
| Groups of one name | The vote compares the names of families, orders and classes. Two computers that each add Felidae therefore still agree on one family. |
| Several values | A species field that takes several values per answer keeps its vote on each value and has no ranks ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## How a field enters the review queue

The consensus rule derives the review queue beside each field's state, so every computer that holds the same records holds the same entries, and no record carries one ([D-265](../decisions.md#records-and-trust)). The code lives in `src/pacha/annotation/consensus/review_queue.py`, and each entry keeps the arrival stamp of the record that sent the field there. The following table gives each reason that the rule derives:

| Reason | The field enters when | The entry stops waiting when |
|---|---|---|
| «flag» | A flag, or an answer coarser than the accepted rank, holds the field for an expert ([D-246](../decisions.md#phase-2-requirements-september-to-november-2026), [UC-02](../use-cases/UC-02.md) V3). While no expert is active, the field enters once the annotators make it, or a coarser rank of it, Final ([D-251](../decisions.md#phase-2-requirements-september-to-november-2026), [D-273](../decisions.md#phase-2-requirements-september-to-november-2026), [UC-37](../use-cases/UC-37.md) step 1). | The field becomes Final, the answers that sent it there are replaced, discarded or accepted by a version of the rule, or a complete genus gives way to «answers disagree» while a coarser rank than PACHA asks is Final (the arbiter's ruling of 22 December 2026, [D-731](../decisions.md#phase-2-requirements-september-to-november-2026), [UC-06](../use-cases/UC-06.md) V5). A field made Final under the waiver waits, still Final, until an expert's or a specialist's answer arrives ([D-251](../decisions.md#phase-2-requirements-september-to-november-2026), [D-273](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| «sensitive species» | An answer names a sensitive species, and as many annotators as the rule asks beside one expert, two by default, agree on a taxon that needs no finer rank ([D-944](../decisions.md#phase-2-requirements-september-to-november-2026)). Under the waiver, the species enters once the annotators make it Final ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026)). | The field becomes Final, too few annotators still agree because one replaced her answer ([UC-06](../use-cases/UC-06.md) V5), or, for the annotators alone, an expert or a specialist agrees on the leader (the point «A second expert» below). A species made Final under the waiver waits, still Final, until an expert's or a specialist's answer arrives. |
| «answers disagree» | As many annotators have answered the field as the rule asks before the experts, five by default, and it is not Final ([D-986](../decisions.md#phase-2-requirements-september-to-november-2026)), or an expert's or a specialist's answer took it out of Final ([UC-19](../use-cases/UC-19.md) E7.1, [D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). A species field also enters when only a coarser rank than PACHA asks is Final, two answers differ at every rank that is enough, and no flag, coarse answer or sensitive species sent it to the experts (the arbiter's ruling of 22 December 2026, [UC-37](../use-cases/UC-37.md) step 1, [D-293](../decisions.md#phase-2-requirements-september-to-november-2026), [D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). | The field becomes Final, its answers disagree no more, the answers that sent it there are discarded, or another of these reasons sends it to the experts instead ([UC-06](../use-cases/UC-06.md) V5). While the answers still disagree, one more answer that leaves no rank Final keeps the entry waiting. |
| «random check» | Every arrived field of its sequence outside an ended track is Final and the draw falls below the share in force, 10% by default ([D-721](../decisions.md#phase-2-requirements-september-to-november-2026)). A later draw gives an entry only to a field that has none or that left Final since its draw ([D-1085](../decisions.md#design-points-fixed-before-the-code)). | The field waits while it stays Final, even when another field of the sequence leaves Final ([D-731](../decisions.md#phase-2-requirements-september-to-november-2026), [D-935](../decisions.md#phase-2-requirements-september-to-november-2026)). An expert's or a specialist's counted answer after the draw ends the wait, and the entry stays, no longer waiting, once the field leaves Final. |
| «blank drawn for the audit» | The field is Final as blank and the same draw falls below the blank share in force ([D-277](../decisions.md#consensus-and-review)). | The same as a random check. A blank that a later animal answer disputes stays Final as blank, so its entry keeps waiting ([D-247](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The following table gives the points that the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| One entry per field and reason | An entry's identifier derives from its field and its reason. When the reason sends the field to the experts again after its wait ended, or a later draw takes a field that left Final since its draw, the entry takes the new arrival's time and waits again. |
| The arrival of a drawn entry | `review_queue_entry` keeps the record of each entry's arrival in `entered_queue_record` (an added column: the update rebuilds Annotation's file, S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A later draw compares that record with the field's last Final arrival, so it tells whether the field stayed Final even when both records share a file ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| The first draw | `first_drawn_at` and `first_drawn_record` keep the first draw that took the field, which a later draw never replaces (added columns: the update rebuilds Annotation's file, S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The validation report judges the rule by what that draw checked ([D-740](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The arrival that made a field Final | The judge follows the field through its arrivals and keeps the arrival at which it last became Final in `final_stamp` and `final_record` of `field_of_a_sequence` (added columns: the update rebuilds Annotation's file, S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The latest of these arrivals over a sequence's fields is the one the draw hashes ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Version in force at that arrival | The draw reads the latest version whose arrival comes at or before that arrival, so a version signed later leaves the draw as it was ([D-1095](../decisions.md#design-points-fixed-before-the-code)). The judge still weighs every arrival with the version in force now, so the task that signs rule versions must give each arrival its own version. |
| Records of one file | Records of one file share a stamp, so the draw orders them by record identifier, as every computer orders arrivals ([D-1091](../decisions.md#design-points-fixed-before-the-code)). `consensus_rule` keeps each version's `arrived_record` for this order (an added column: the update rebuilds Annotation's file, S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so when a coordinator sends versions 2 and 3 in one file, version 3 is in force at every later arrival. |
| Fields of an ended track | The draw leaves out the rows of a track that a counted removal ended, as `find_fields` and the standings that pick the next sequence do. Nobody answers those rows, so they lose their drawn entries, and a waiting removal leaves them in the draw until it arrives ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Fields that wait | The draw reads a field from its arrival on, which a record of the field gives or, after a refusal, the first answer to it that counts, since a waiting field is on its author's computer alone ([D-370](../decisions.md#records-and-trust), [D-1085](../decisions.md#design-points-fixed-before-the-code)). Example: an annotator's first answer to Animal 2 waits while three others agree on Animal 1, and every computer draws the sequence at the same arrival. |
| A track that ends last | Each removal's arrival, which `removal_record` keeps in `arrived_at` (an added column: the update rebuilds Annotation's file, S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), draws the sequence again. The draw still hashes the last Final stamp, and the fields enter the queue at the latest removal's arrival when it comes later: fields Final at 10:05 and removals at 10:20 and 10:25 draw with 10:05 and enter at 10:25 ([D-1085](../decisions.md#design-points-fixed-before-the-code)). |
| A second expert | The first expert's agreement on a sensitive species ends the mark `waiting`, since annotators may answer again ([D-741](../decisions.md#consensus-and-review), [D-944](../decisions.md#phase-2-requirements-september-to-november-2026)). The reads of the experts and the coordinators still count the entry as waiting while the field is not Final and an answer of an expert or a specialist stands on it. |
| Doubts with a record of their own | An expert's doubt from an analysis waits while its field is not Final ([D-731](../decisions.md#phase-2-requirements-september-to-november-2026), [D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). A disagreement of the audit waits on a Final field too, until an expert or a specialist answers after the audit, by stamp and then by record identifier ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Who marks those doubts | The rule rewrites only the entries of its five reasons, so these two stay as their records gave them, and `mark_recorded_doubts` writes their marks after each judgement of the field. The arbiter decided these waits and the second expert's on 23 December 2026, and the project lead may reopen the decision ([D-1114](../decisions.md#how-the-coding-runs)). |
| Reasons left to other tasks | A disputed blank and an individual to confirm come with the tasks that build them. |

## How the audit checks the Final fields

The audit of the rule checks the Final fields of one observation field with two statistical models, and lists each field where a model is surer of another value than the audit line ([D-739](../decisions.md#phase-2-requirements-september-to-november-2026)). Either model is enough to list a field ([D-725](../decisions.md#phase-2-requirements-september-to-november-2026)). The code lives in `src/pacha/annotation/consensus/audit.py` and `audit_models.py`, which store nothing. Accepting or declining a calibration saves the audit's disagreements ([UC-47](../use-cases/UC-47.md)). The calibration preview shows the audit, and the validation report replays its two models on the checked sequences ([what the calibration page shows](#what-the-calibration-page-shows)).

The following table defines the terms of the audit:

| Term | Definition | Example |
|---|---|---|
| MACE | Multi-Annotator Competence Estimation: a model that learns how often each person answers from knowledge rather than guessing, and which values she gives when she guesses. | Four annotators who answer brocket deer on most sequences learn a competence under 0.25. |
| hierarchical Dawid-Skene model | A model that learns how often each person gives each value when each value is the true one, her confusions. A person with few answers borrows the confusions of her peers. | Annotators who give brocket deer for every white-tailed deer make three brocket deer answers a likely white-tailed deer. |
| audit line | How sure a model must be of another value to list a Final field: a parameter of the consensus rule, 0.70 by default, from 0.51 to 0.99. | A model 71% sure of goat lists a field Final as deer, and a model 70% sure does not. |
| expectation maximisation | Learning in rounds: each round estimates every field from the people's figures, then learns the figures from those estimates. | Both models stop when no estimate moves by more than a millionth between two rounds, or after 200 rounds. |

The audit takes the fields of one observation field and works in the following steps:

1. The audit keeps the answers that the vote counts: counted answers ([CE-7](../use-cases/common-exceptions.md#ce-7)), each author's newest ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026)), and only those that vote. A flagged answer and an annotator's unknown therefore stay out ([D-292](../decisions.md#phase-2-requirements-september-to-november-2026), [D-249](../decisions.md#phase-2-requirements-september-to-november-2026)).
2. Each model learns from the votes of every field it receives, Final or not, and estimates the most likely value of each field.
3. Each Final field where a model's value differs from the rule's and lies above the line becomes a `Disagreement`, with one finding per model that found it.

The following table gives the points that the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Fields the audit covers | The audit covers species and list fields of one value per answer, because a disagreement names the value that its model prefers, its `preferred_value`. A count, a behaviour and an individual stay out, and so does a model that prefers not visible or unknown. |
| Both models on one field | The disagreement keeps each model's finding under the names of the saved `AuditDisagreement`: `found_by`, `preferred_value` and `confidence`. `surest` gives the surer finding for that record, and of two equally sure findings MACE's comes first. |
| The sentence | The core writes no screen text ([D-1063](../decisions.md#rules-of-the-code)), so `Disagreement.sentence` is a key: one model, both models on one value, or both on two values ([D-716](../decisions.md#phase-2-requirements-september-to-november-2026)). The window words the key in each person's language with the rule's decision, the values and the confidences ([D-775](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Peer groups | A person borrows the confusions of her role group: annotators, or experts with specialists, as the calibration pools them ([D-722](../decisions.md#phase-2-requirements-september-to-november-2026)). A person who answered in both roles counts once in each, as each answer keeps the role of its arrival ([D-914](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Imagined answers | MACE imagines one knowing answer and one guess of each person and one guess of each value, so no figure reaches 0 or 1. The hierarchical model imagines one right and one wrong answer of each group and one field of each value, and weighs a group's accuracy as two answers of the group and its confusions as two answers of each person. |
| Where learning starts | Both models start from the votes, with no random restart, so every run gives the same result: MACE from a competence of 0.5 and even guesses, the hierarchical model from each field's share of votes. A group that outvotes the others on every field therefore stays the one the models believe. |
| Order and names | Every sum adds whole units of 2^-40 as integers, exact in any order, as the vote adds millionths ([D-1044](../decisions.md#technology-of-the-modules)). The order of the answers and the people's identifiers therefore change no result. |
| Time | On one core of an AMD EPYC 7742 server, 5,000 fields of 60 values with four votes each took about 2 s with MACE and 12 s with the hierarchical model. |

## How a calibration learns, is signed and judges every field again

A calibration learns each person's reliability from the answers that experts checked, and a coordinator signs it ([UC-47](../use-cases/UC-47.md)). `checked_answers.py` reads the checked answers and `consensus/learning.py` turns them into figures, with no storage. A person's figure starts at her role's average and moves toward her record: (right + K × average) / (checked + K), where K counts imaginary answers at the average ([D-714](../decisions.md#phase-2-requirements-september-to-november-2026), [D-722](../decisions.md#phase-2-requirements-september-to-november-2026)). For example, 9 right of 10 random checks, pulled toward 0.81 with K = 20, give 0.84. Her easy and hard scores then mix by her share of each kind of work, and the role's range holds the mix ([D-738](../decisions.md#phase-2-requirements-september-to-november-2026), [D-708](../decisions.md#phase-2-requirements-september-to-november-2026)).

The following steps carry a calibration from its preparation to every computer:

1. `prepare_calibration`, which the Clock calls, writes a `CalibrationPrepared` that names the coordinators to tell ([D-712](../decisions.md#phase-2-requirements-september-to-november-2026)).
2. `accept_calibration` checks the rule version, the answers that arrived and the calibration counted, in that order (UC-47 E3, E5, E6). The command writes one act of three records: `Audit`, `AuditFlags` and `Calibration`.
3. `decline_calibration` writes the `Audit` and the `AuditFlags` alone (UC-47 V3), and `return_to_calibration` writes a `Calibration` that copies an earlier one or holds no figure ([D-711](../decisions.md#phase-2-requirements-september-to-november-2026)).
4. `CalibrationHandler` keeps a calibration that replaces the one counted at its arrival and was computed under the version that rules then ([D-710](../decisions.md#phase-2-requirements-september-to-november-2026), UC-47 E7). The judge then reads every field of the organisation again with the new figures ([D-731](../decisions.md#phase-2-requirements-september-to-november-2026)).
5. `AuditHandler` places each disagreement in the review queue with the reason «disagreement of the audit».

The following table gives the points that the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Checked answer | Each current blind answer that kept a role at its arrival, on a Final field that another blind expert's answer confirms, unless the field is Final as unknown or holds an individual ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-914](../decisions.md#phase-2-requirements-september-to-november-2026)). A field that takes several values, such as the behaviour, checks each answer on every value, current or retired, that some answer names, as the vote counts it, except a value that joined the list after that answer ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026), [D-886](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Species answer | A species answer is right when it names the taxon of the Final field at the coarser of their two ranks ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). An expert confirms a field only with an answer at its settled rank or finer. |
| Count answer | A count agrees only when it equals the Final count, since no stored answer marks a count raised by hand yet. The task that stores such counts must let them agree within the rule's tolerance of the Final median, as the vote will ([D-693](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Easy and hard | A field that reached the experts by escalation, or that names a sensitive species, is hard; every other confirmed field is easy. |
| Strength of the pull | K comes from the spread: how much the people's shares of right answers differ, less the difference that chance alone gives with that many answers. The spread is held at 0.02 or more and K at 1 or more, so the pull never becomes total. |
| Flag | An annotator is flagged when, with every answer right at the other annotators' share, as many right answers or more have a chance under 5% ([D-960](../decisions.md#phase-2-requirements-september-to-november-2026)). Against the others' 70%, 10 of 10 has a chance of 0.028 and is flagged; one annotator alone never is. |
| Role averages | The calibration keeps the annotators' and the experts' averages and K, which the planner decided ([D-1114](../decisions.md#how-the-coding-runs)). The averages are the targets of the pull, and the vote never reads them; a return to the roles' starting values keeps none. |
| Preview checks | The preview's identifier is a UUID version 7, whose time says when PACHA computed it. An answer that arrived later, or a figure that moved, refuses the acceptance (UC-47 E5). |
| Model precision | A precision names its category by the identifier of the field value, which the preview's `category` carries. |
| The audit's finding | `AuditFinding` gains `preferred_value`, the value that the saved disagreement names (A131). |
| The Clock's author | The Clock's record names the coordinator whose key signs it on this computer, since Synchronisation refuses a record whose author does not hold that key ([D-580](../decisions.md#records-and-trust)). A computer whose key no coordinator in force holds writes nothing. |

The flags travel in their own record, which the core's folder table sends to the coordinators' folder ([D-354](../decisions.md#privacy-and-storage), [D-960](../decisions.md#phase-2-requirements-september-to-november-2026)). The audit still goes to the shared folder with the preferred value of each disagreement; a later task must keep a restricted field's values in the folder that holds them ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)). The class diagram's `Calibration`, `Audit` and the two kinds of `Reliability` are frozen data classes in `domain.py`; the links of a reliability to its calibration live in the record, so they take no `create` method.

## How the Clock's schedule and the experts' check are set and run

A coordinator sets when the Clock prepares a calibration and how the experts check the same Final sequences blind ([UC-47](../use-cases/UC-47.md) V4, V6). `set_calibration_schedule` and `set_experts_check` each write an `OrganisationSettings` record that carries every setting, and a setting counts once its record arrives. The Clock stays off until a schedule arrives, and «never» turns it off again ([D-712](../decisions.md#phase-2-requirements-september-to-november-2026)). No code calls `prepare_calibration` at the scheduled hour yet.

`experts_check.py` starts each check at the arrival of one record and writes the check's rows. Every computer derives the same check, so no record carries it and a replay rebuilds its rows. The check starts for the following causes ([D-726](../decisions.md#phase-2-requirements-september-to-november-2026)):

- the start: the organisation's Final sequences first reach the number set, 100 by default;
- an expert joins or leaves once the start has run, unless the coordinator turned that cause off;
- a campaign, when she asks for one: the Final sequences of one survey first reach that number.

A check whose time comes while fewer Final sequences exist waits until they reach the number. A judged record, a setting, a batch, a membership, a withdrawal or a version of a field may change the count, so the subscriber looks for a due check after each of them (`experts_check_records.py`). An expert joins or leaves by a grant of the role, by its removal, or when a coordinator sets the person active or inactive or deletes the person ([UC-36](../use-cases/UC-36.md)).

A sequence is Final when every field that the check reads is Final. The check reads the fields that every computer holds alike: their records arrived, every member reads them and no arrived removal ended their track. The table `final_sequence` keeps the Final sequences and `final_sequence_surveys` their surveys, so an arrival counts without reading every field again. With 100,000 sequences of five fields, the nightly benchmark holds one arriving answer to the 36 ms of [QA-8](../quality-attributes.md).

The draw leaves out every sequence with a field whose answers an expert taking part showed as coordinator ([D-782](../decisions.md#phase-2-requirements-september-to-november-2026)). Each expert taking part receives one review batch, marked as an experts' check, that holds every field the check reads in the drawn sequences ([D-742](../decisions.md#phase-2-requirements-september-to-november-2026), [D-743](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives the points that the code decides beyond the design, each of which the project lead may reopen ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| The whole setting | The record carries the causes, the Final sequences needed and the experts chosen beside the size, which the class diagram's `change_experts_check(sequences)` lacks. Annotation keeps them in `organisation_settings.experts_check`. |
| The record that set the check | A record that changes another setting carries the check unchanged, so `check_arrived_at` keeps the arrival of the last record that set the check. The body's `set_at` tells a check set again with the same values from one carried along. |
| The draw | Each sequence hashes its identifier, the arrival stamp of the record that set the check and the arrival stamp of the record that started the check, joined by «\|», and the lowest hashes enter ([D-1085](../decisions.md#design-points-fixed-before-the-code), [D-1092](../decisions.md#design-points-fixed-before-the-code)). The starting check takes the founding's arrival. |
| Who takes part | By default every active expert takes part. Once a coordinator chooses, the chosen people still active take part, with every expert who joined after that setting arrived. |
| Fewer than three | One of the three people chosen may leave, and nothing ranks the experts left out. Every active expert then completes the group ([D-742](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Fewer than two | One expert measures no error, so the check keeps its row and draws nothing ([D-742](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A joining before the start | A joining or a leaving before the start has run starts nothing, since the start asks the experts of its own arrival. A setting that turns the cause off also drops a check that waits for the number. |
| A campaign | A survey counts the Final sequences that its annotation batches asked, and a sequence of two surveys counts in both ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). A setting that asks for campaigns starts the check of every survey that already reached the number. |
| One check at one arrival | The records of one file share a stamp and count as one arrival ([D-1091](../decisions.md#design-points-fixed-before-the-code)), at which an organisation starts one check at most. The check serves every cause due then, so no expert receives the same fields twice, and the start serves as the first check of a survey that reaches the number with it. |
| A later record of the same file | A record that brings another cause, or by which an expert joins or leaves, replaces the check that an earlier record of its file started; the new check serves both causes and asks the experts on hand after that record. An answer that only adds a Final sequence leaves the check as it stands. |
| A check of several surveys | The check draws from all their sequences together, so a survey with few of them may give none, and no later check covers that survey. For example, a check of 4 sequences over a survey of 200 and a survey of 4 can draw all 4 from the first. |
| A deleted expert | A deleted expert counts until the record of the deletion arrives, and that record is a leaving like any other. The people view reads the person and the deletion from their records, which outlive the person's row ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)), so a replay derives the same checks. |
| Restricted fields | A field with restricted readers neither counts nor enters a batch, since its answers reach only its readers' computers ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)). The draw then agrees on every computer. |
| Withdrawn sequences | A withdrawn sequence neither counts nor enters the draw ([D-537](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The batch | The batch is never on offer, names its expert in `review_batch.checked_by`, and holds Final fields, so it is easy ([D-738](../decisions.md#phase-2-requirements-september-to-november-2026)). Its code starts with «EXP» where a cut batch shows its survey's code ([D-348](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The reason | Every field of the batch has the reason «Comprobación al azar», which the batch's summary and the review screen of the batch's own expert read from the batch. The check adds no entry to the review queue. |
| The schedule | The Clock runs on a whole hour, on day 1 to 7 of a week or 1 to 28 of a month, since every month holds day 28. |

`get_experts_check_setting` shows the setting in force, and `get_check_precision` tells how precisely a check of a given size measures an error near 5%: 100 sequences to within 4.3 points and 460 to within 2.0 ([D-743](../decisions.md#phase-2-requirements-september-to-november-2026)). The review tasks show the experts' batches from `review_batch.checked_by`.

## What the calibration page shows

Ten queries give the calibration page its content ([UC-47](../use-cases/UC-47.md)). The following table gives where each answer comes from:

| Query | What it reads |
|---|---|
| `get_calibration_preview` | What the checked answers teach, beside the figure in use, and the audit of the Final fields. `calibration_effect.py` judges each field twice, with the calibration in use and with the proposed one, and lists each field whose Final state differs. |
| `get_calibration_result` | The counted calibration. Each field is judged just before the calibration arrived and once it had arrived, with only the answers that had arrived by then. |
| `get_return_warning` | Each figure and drawing weight that a return would change, and how many fields would become or stop being Final. |
| `get_counted_calibration`, `list_calibrations` | The calibration in use, and the history with the calibrations that did not count (UC-47 E2, E7). |
| `get_latest_rule_change` | The newest version of the rule, with who signed it and when (UC-47 E3). |
| `get_calibration_schedule`, `get_experts_check_setting`, `get_check_precision` | The settings of the previous section. |
| `get_validation_report` | The sequences that experts checked at random, decided again by four methods. |

`validation_report.py` builds the validation report, and `consensus/replay.py` and `consensus/validation.py` hold its pure rules. The report finds the moment at which each checked field became Final. The rule, in the version now in force, then decides the field again with only the answers and the calibration that had arrived by that moment, and the other three methods read the same answers ([D-740](../decisions.md#phase-2-requirements-september-to-november-2026)). The four methods are the rule in use, plain majority, MACE and the hierarchical Dawid–Skene model. Each figure is a share of sequences with a 95% interval, which 1,000 seeded picks of whole sequences give, so every computer shows the same one ([D-740](../decisions.md#phase-2-requirements-september-to-november-2026)).

The following table gives the points that the code decides beyond the design, each of which the project lead may reopen ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| A checked field | A Final field of one value that a random check or an experts' check drew, and whose Final value an expert gave blind after the first draw. Counts, fields of several values, fields Final as unknown and fields that a sequence gained after its draw stay out. |
| A right sequence | A method is right on a sequence when it gives the experts' value on every checked field of it. A tie decides nothing, so it counts as wrong. |
| A species and its genus | The report compares two species at the coarser of their ranks, so the genus Leopardus is right against Leopardus tigrinus, whether a method or a person names it ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). An expert who names only the genus checks no species. |
| The experts' agreement | `expert_agreement` compares each expert with the finest answer that more than half of the others gave, and an answer of Leopardus tigrinus gives the genus Leopardus too ([D-742](../decisions.md#phase-2-requirements-september-to-november-2026), [D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). Two others who name two species of one genus share no answer, so the expert is compared with nobody on that field. |
| A rule that now asks the species | A field whose answers agree only on the genus is Open under such a version, and while no species leads, its Final genus is the decision of the rule, whether or not the list holds a value of it ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). A genus that leads without being Final decides only when the list holds it, as in an export ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The answer of a field left Open | When the version in force leaves a field Open, the rule decides the value ahead or the Final taxon, whichever is finer, and its sureness is that of the vote at the rank of that answer ([UC-47](../use-cases/UC-47.md) V2). With neither, a not visible or an expert's unknown that leads decides, since both are votes ([D-564](../decisions.md#phase-2-requirements-september-to-november-2026), [D-748](../decisions.md#phase-2-requirements-september-to-november-2026)), and a tie decides nothing ([D-530](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The group of a species answer | The report counts a species answer at its author's figure for the group in which the version now in force places the species ([D-715](../decisions.md#phase-2-requirements-september-to-november-2026)). When the calibration known when the field became Final holds no figure for that group, she counts at her role's starting value ([D-695](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A genus that the list lacks | A species field Final at a genus of which the list holds no value stays out of the report, since the recall of each species has no name for it. The audit leaves the same field out. |
| How a model learns | A model is fitted again once the known votes have grown by half, so an early field meets a model that knew little. The votes on the fields that a fit decides never teach it. |
| The month | A sequence belongs to the month of its draw, in UTC. |
| Confidence | `confidence_fit` is the share right among the fields that a method declares at least 95% sure. The figure stays empty when no field is that sure, and so does each share of `confirmation_by_kind` without an answer. |
| Which answers count | `confirmation_by_kind` compares only the answers that name a species. `answers_per_final_field` counts the newest answer of each person when the field became Final, since the vote reads no other ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The strict rule | `strict_rule_fields` counts the checked species fields whose Final value is not sensitive although an answer known at the Final moment names a sensitive species ([D-948](../decisions.md#phase-2-requirements-september-to-november-2026)). A field Final as a sensitive species stays out. |
| Weights and precisions | The preview gives no drawing weight and no model precision yet. Annotation's file holds neither a vote on boxes nor a stored proposal, from which they would be learned. |
| Nothing to show | `get_calibration_preview` refuses with `NothingToLearn` when no expert confirmed an answer (UC-47 E1). A query of the counted calibration refuses with `UnknownIdentifierError` when none counts. |
| Calibrations that did not count | `CalibrationHandler` keeps each one in the table `uncounted_calibration` (an added table: the update rebuilds Annotation's file, S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A return to one of them | `list_calibrations` lists a calibration that did not count with `counted` false. Both `get_return_warning` and `return_to_calibration` refuse such a calibration as their target. |
| A drawing weight on one side | When only one of the two calibrations holds a person's drawing weight, `get_return_warning` names no change of that weight, since no starting weight exists. |
| Starting values | A person whom a calibration does not name has the starting value of her role group ([D-711](../decisions.md#phase-2-requirements-september-to-november-2026)). Her checked answers tell the group, else all her answers, else the role that she holds. |
| What arrived since | `since_first_computed` counts a field as confirmed when it teaches the calibration now and did not at the first computation (UC-47 E5). An expert's answer that changes nothing counts among the other answers. |
| An expert's finer answer | An expert who names a species of a field's Final genus counts in `since_first_computed` as confirming the field while it stays at the genus. The field counts as changed once her answer makes the species Final, since its value is then another one. |
| An absent expert's waiver | The preview, the result and the audit judge without the experts on hand, as the preview of a rule does. A field that only the waiver of an absent expert made Final ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026)) therefore enters neither the changes nor the audit. |
| When the rule changed | `get_latest_rule_change` gives the minute at which the coordinator signed the version, which UC-47 E3 and E7 name. The contract reads the arrival instead. |
| Earlier changes | `earlier_changes` counts the earlier calibrations that made the field Final or took it out of Final ([D-935](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Changes of one figure | `ValueChange` names the species group or the field of a reliability, so the warning can say «on birds» (UC-47 V5). |

## How an expert answers, escalates and sets aside a doubtful field

The commands `record_answer`, `escalate_fields`, `set_aside_field` and `keep_partial_work` of [UC-16](../use-cases/UC-16.md) and [UC-19](../use-cases/UC-19.md) are built. An expert or specialist holds a doubtful field through a review batch or through an escalation, and every answer, escalation and opening is a record ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives the records of each command:

| Command | Records of the act | Rows derived |
|---|---|---|
| `record_answer` | One `Answer`; one `BoundingBox` per box she fixed or drew; one `NotPublicMark` per medium that shows a person or a vehicle; the assignment's opening, the first time she works it (an `EscalationChange` for an escalation) | `observation`, `answer`, `observation_values`, `bounding_box`, `not_public_mark`, `assignment` |
| `escalate_fields` | One `Escalation` when she names a person; one `Message` per field handed on; a version of the `HeldField` record that ends each holding in her review batch | `assignment`, `escalation`, `escalation_escalated_fields`, `message`, `held_field` |
| `set_aside_field` | The assignment's opening, the first time (an `EscalationChange` for an escalation); her work goes to `LocalWorkStore` only ([UC-16 V5.2](../use-cases/UC-16.md)) | `assignment` |
| `keep_partial_work` | None; [her unsaved work](#how-pacha-keeps-the-work-that-a-reviewer-has-not-saved) goes to `LocalWorkStore` only ([UC-16 E3.1](../use-cases/UC-16.md)) | None |

The service checks in the order of each sequence diagram, and each refusal writes nothing. The following table gives the checks:

| Command | Check | Exception | Rule |
|---|---|---|---|
| `record_answer` | She is active and holds the expert role, or the specialist role on a field that is not Final. | `AnswererLostRole` | UC-16 E7, V9 |
| `record_answer` | One of the assignments of hers that hold the field is open, when any holds it. | `AssignmentNoLongerOpen` | UC-16 E8 |
| `record_answer` | She has no locked answer of her own on the field. | `AnswerLocked` | UC-16 V12, [D-737](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `escalate_fields` | The person named can receive at least one of the fields that she holds. | `RecipientCannotReceive` | UC-19 E1, E6 |
| `escalate_fields` | She holds at least one of the fields through an open assignment. | `FieldNoLongerHeld` | UC-19 E4 |
| `set_aside_field`, `keep_partial_work` | An open assignment of hers holds the field. | `AssignmentNoLongerOpen` | UC-16 E8 |

An escalation never waits in the outbox. While the cloud store is silent, the local API refuses `escalate_fields` before the service runs, so nothing is saved and the field stays in her batch ([UC-19](../use-cases/UC-19.md) E9, [CE-4](../use-cases/common-exceptions.md#ce-4)). When the connection drops just after she escalates, [PACHA takes the escalation back](synchronisation-and-membership.md#pacha-takes-back-an-act-that-never-reached-the-store) with its messages. [A silent store](synchronisation-and-membership.md#while-the-store-is-silent-an-act-that-needs-it-saves-nothing) gives the rule.

An answer through an escalation counts as one through a review batch: it counts when its record reaches the cloud store while its assignment is open ([D-370](../decisions.md#records-and-trust)). `EscalationHandler` writes the rows of an escalation while the verdict of its record still waits, with `arrived` false, and takes them back when the verdict is NotCounted. A later version of a held-field record ends the holding and writes the ended row itself when it arrives first, so any arrival order gives the same rows ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). While that version waits, its period carries the mark `waiting`, since [the places of the batch](#how-pacha-counts-the-places-of-a-batch) still count the doubt. When that version is NotCounted, the holding returns to its open period, and a review batch kept to coordinators is kept again.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Who holds a field | An assignment of hers holds a field while its review batch holds a doubt on its sequence and field, which covers the row of each animal, or when it is an escalation that names it. A closed assignment still names its field, so the checks tell a closed hold from none. |
| A cancelled review batch | A review batch that a coordinator cancelled holds no field for her, even before the records that close her assignments arrive ([UC-19 E4](../use-cases/UC-19.md)). |
| A field that she escalates on | The field leaves the fields escalated to her at the first later escalation of hers that names it ([UC-19 main.2](../use-cases/UC-19.md)), so any arrival order gives the same rows. Her computer holds nothing she handed on while the record waits, but the state of her escalation moves only when that record arrives and counts, so a refusal leaves nothing to undo. |
| A field that comes back to her | A field that returns to her through a second escalation ([UC-19 E3](../use-cases/UC-19.md)) and goes on again left the first escalation when she first escalated it on, so the first escalation keeps its completion moment. |
| A closed escalation | An escalation that she handed back, or that a coordinator reassigned or cancelled, stays closed when her escalation of its field arrives or does not count, since only an Issued, Being worked or Complete escalation derives its state from its fields. |
| A field escalated on to nobody | No record ends her hold, since the contract writes only the escalation, the messages and the ended holdings. The field stays hers until a task decides how its end is recorded. |
| A give-back while her escalation on waits | A give-back counts when it arrives while the received escalation, Issued or Being worked, still holds the field, and this check reads only escalations that arrived and counted. A give-back that arrives before her escalation of the field on therefore counts on her computer too, as on every other computer ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| The opening of an escalation | The holder of an escalation, a specialist too, opens it with an `EscalationChange` record, which `written_types.py` maps to the contracts' «Assignment» ([C13 of D-1066](../decisions.md#rules-of-the-code)). The arrival check therefore counts a specialist's opening and still refuses a specialist's `Escalation`, which only an expert writes ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The assignment of an answer | The answer comes through the earliest open assignment of hers that holds the field, by its issue time. |
| A Final field that no assignment holds | `record_answer` takes the answer as an expert's correction, as [How an expert corrects a Final field](#how-an-expert-corrects-a-final-field) says (I-19). |
| A Complete assignment | `AssignmentNoLongerOpen` follows exception X3, so it names only Reassigned, Handed back and Cancelled. A Complete assignment still takes her answer, which counts as one more vote ([UC-19 E7](../use-cases/UC-19.md)). |
| Consistency rules | The command checks none (P5): the screen asks `list_broken_consistency_rules` before it saves, as the annotator's screen asks `list_rule_violations`. |
| Value, count and rank | A list field takes `value` and a number field takes `count`, never both. A `rank` must be the rank of the species value. |
| Boxes | Her boxes lie on the track of the field's answer. An edit of another track, a box that the detector proposed or a medium outside the sequence is refused, and a box she placed or PACHA filled keeps that kind. |
| Not-public marks | A medium gets a mark when she draws a box of a person or a vehicle on it, or when her value is a person on the field's track ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Who receives | The first reason that applies refuses the person named: inactive, no expert or specialist role, a field kept from her roles ([D-955](../decisions.md#privacy-and-storage)), a flag of hers, an answer of hers. |
| Fields left in place | `escalate_fields` hands on only the fields that she holds and the person named can receive, and leaves the others in her batch ([UC-19 V2](../use-cases/UC-19.md)). |
| Time limit | `TimeLimitView.get_escalation_days` gives the days of the person's latest specialist grant in force at the trusted time, so a grant that ended or was removed gives none. It gives none too when that grant names no days, and an expert's escalation carries none ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026), [D-278](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The end of a holding | The version supersedes the holding's record and never ends before its start. Only a field that she holds in a review batch has a holding to end, and `end_hold` takes her own, never another expert's. |
| A batch kept to coordinators | A review batch whose holdings of a field kept to coordinators have all ended is offered to everyone ([D-1021](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Signatures | `save_answer` and `raise_doubt` take the trusted time, and `refusal_for` takes the reading of the person named. `Answer.create` takes no time on screen for an expert. |
| Unread holders | A field carries its `FieldHolders` only when the service read them for an act of an expert. A method that needs them refuses a field read without them. |
| An escalation of nothing | The constructor of `Escalation` refuses an escalation that holds no field or has a time limit of zero or less ([C9 of D-1066](../decisions.md#rules-of-the-code)). |

### How PACHA keeps the work that a reviewer has not saved

The command `keep_partial_work` keeps the boxes and the chosen value that an expert or a specialist has not saved yet on the doubtful field open on her screen. The window is to call the command after each of her changes, so a power cut loses at most the last one ([UC-16](../use-cases/UC-16.md) E3, [D-577](../decisions.md#records-and-trust)). The command writes no record, because an answer counts only once she saves it ([D-1050](../decisions.md#technology-of-the-modules)). Her work stays on her computer, in the table `unsaved_field_work` of Annotation's file, in place of the work kept before it on the same field ([D-455](../decisions.md#phase-2-requirements-september-to-november-2026)).

The columns `left_open_in` and `left_open_at` tell the two kinds of unsaved work apart. The row of a field that she left open carries the assignment through which she worked it and the time of her last change; the row of a field that she set aside carries neither. In the next session `get_next_doubtful_field` gives the field that she left open first, with her work in `kept_work` and `recovered` true. For example, an expert redraws the box of a spectacled bear and the power goes off. PACHA opens again on that field with the box as she drew it, although another field is less certain.

The arbiter added the command to the catalog on 24 December 2026, and the code decides the following points that its contract leaves open. Each is reopenable ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| What ends it | `record_answer` and `record_individual_answer` drop the kept work once her answer is on the disk, so an interruption between the two loses nothing. `set_aside_field` empties both columns, and the field returns after the others with her work and `recovered` false ([UC-16](../use-cases/UC-16.md) V5.2). |
| Several fields | The fields left open come before any other, the one she changed last first. |
| When the window says that PACHA recovered her work | `recovered` is true as well when she leaves a changed field without answering and returns in the same session ([UC-16](../use-cases/UC-16.md) V11), because the file keeps no mark of a session. The window therefore says so only for a field that she has not changed since the window opened. |
| The field that the work belongs to | `kept_work` and `recovered` speak of the first field of `fields`. The field that comes next therefore leads that list, whatever the lead of the other doubtful fields of its sequence. |
| The pager | `get_adjacent_doubtful_field` gives the kept work of the field that she moves to, by the same two parts. |
| A closed assignment | The command refuses her work with `AssignmentNoLongerOpen`, and the work left open through that assignment is lost ([UC-16](../use-cases/UC-16.md) E8). |
| A field held twice | A field may belong to her review batch and to an escalation that names her. Her work shows through either one while the assignment that she worked through is open. |
| Repair | A field whose sequence came back from repair stays last, unless she changed the field after the return ([UC-16](../use-cases/UC-16.md) E1.2). |
| An answered field | Work on a field that she already answered stays in the file and shows at the pager. That field no longer waits for her, so `get_next_doubtful_field` does not offer it. |
| The next animal | `get_next_animal_to_identify` offers first the animal whose field she left open. `AnimalToIdentify` has no part for her work, so the window cannot show the work again. |
| A full cloud store | The command runs while the store is full or refuses writes, because it writes no record ([acts of a full store](synchronisation-and-membership.md#a-refusing-or-full-store-decides-each-act), [D-594](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Hand-back | `get_hand_back_preview` names the field that she changed last as the open one. The other fields left open come first among those set aside, since a hand-back loses the work on each ([D-483](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## How a person converses on a sequence

The commands `write_message`, `erase_message_text`, `open_field_messages` and `open_reply` of [UC-45](../use-cases/UC-45.md) are built. Every act is a record ([D-265](../decisions.md#records-and-trust)), and the module's subscriber derives the rows when the bus hands the record over, first on the computer that made it and again at its arrival ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). [What a person reads of a conversation](#what-a-person-reads-of-a-conversation) describes the queries. The following table gives the records of each command:

| Command | Records of the act | Rows derived |
|---|---|---|
| `write_message` | One `Message`, signed by the author and dated | `message`, with `counted` at 1 while the record waits |
| `erase_message_text` | One `MessageErasure` with the coordinator's reason | `message_erasure`; the message's row loses its text and keeps its author, role, date and field. The erasure's `place` holds these and whether the message counted, since the message's record loses its body ([D-957](../decisions.md#phase-2-requirements-september-to-november-2026)) |
| `open_field_messages` | One `ShownField` that closes no answers, which the handler of the shown fields derives ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)) | `shown_field`; the field's `shown_by`; the not-blind mark of her later answers on the field ([D-782](../decisions.md#phase-2-requirements-september-to-november-2026)); the locks of her answers on the sequence, set again from the rows |
| `open_reply` | One version of each flagged answer of hers whose reply she has not opened, which holds the whole answer and the moment ([D-265](../decisions.md#records-and-trust)) | `answer_reply_opening`; the answer's `reply_opened_at`; the locks of her answers on the sequence |

The service checks in the order of each sequence diagram, and each refusal writes nothing. The following table gives the checks:

| Command | Check | Exception | Rule |
|---|---|---|---|
| `write_message` | The person named can read the messages about the field. | `AddresseeCannotRead` | UC-45 E3, V9 |
| `write_message` | The text holds no coordinates, phone number or e-mail address. | `MessageCarriesPrivateData` | UC-45 E6, [D-1011](../decisions.md#phase-2-requirements-september-to-november-2026) |

An erasure shows at once on the computer where the coordinator made it. A record that the arrival check refuses changes no row, and a refused erasure starts a replay on that computer, which brings the text back. A shown field leaves the field's list when its record is refused, and a refused message keeps its row with `counted` at 0 ([UC-45 E2](../use-cases/UC-45.md), [D-370](../decisions.md#records-and-trust)).

An opening locks her answers on that sequence at once on her computer, and it judges the answers of hers that arrive later from its own arrival on: such an answer does not count, with the reason «given after her answers closed» ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). Her answers on another sequence still count and stay open. An answer that arrives after the opening on an assignment already closed keeps the reason «assignment closed», since the closed assignment is judged first.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| The row of a field answered per animal | A message and a choice to read early meet the row of the field that arrived first, or one that waits while none arrived, so the row of a new animal never parts the messages of one field ([UC-52 V7](../use-cases/UC-52.md)). A reply meets the row of the message it answers ([D-276](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Who holds a field answered per animal | A message names the observation field and no animal, so the conversation reads the answers, flags and escalations of every row of that field in the sequence. The search for a reply to her doubt looks for a message on any of those rows too. |
| Who cannot read | The first reason that applies refuses the person: inactive or no role in force; a field kept from her roles ([D-955](../decisions.md#privacy-and-storage)); then her highest role. A specialist needs an escalation or a review batch ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026), [D-504](../decisions.md#phase-2-requirements-september-to-november-2026)), an annotator a field whose flagged rows are all Final, and an ML practitioner never reads ([D-275](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| When an annotator reads a field answered per animal | She reads once every row she flagged is Final, and the row where the messages meet plays no part, since the consensus rule judges each animal's row on its own. `open_reply` opens her answers by the same test, so it never opens a reply that the barrier hides ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A row of an ended track | The conversation reads every row of the field, so a row of a track that a join or a removal ended counts like any other ([UC-02 V7](../use-cases/UC-02.md)). The consensus rule never judges such a row again, so a flagged answer of hers left on it would stay Open and keep her from reading; no act of the design leaves one there. |
| Which row decides for a coordinator | The row where the messages meet, which is the row that arrived first, says for the whole field whether it is Final and whether she showed it. `open_field_messages` acts on that row, so the conversation never counts a message that she cannot show ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A flag's doubt that arrives refused | The handler still sets `flagged` on her answer, so she stays among the flaggers who read the field once it is Final, and `open_reply` can still open her answer. UC-45 E2 keeps the message out of the conversation and says nothing about the flag, so the planner may reopen the choice. |
| An expert who has not answered | She is no barrier: she reads once she has answered, which the notice of the person named tells. |
| The role she writes in | A person who answered the field writes as an expert or a specialist, and any other as her highest conversation role, a coordinator first. A person with none of the three is refused. |
| What a reply to her doubt is | A message about the flagged field, on any row of it, that is no flag's doubt and no escalation's and that counts. A field that became Final without one leaves her answers open, and the call writes nothing ([UC-45 E5](../use-cases/UC-45.md)). |
| The cited moment | The service checks that the cited medium belongs to the sequence. No view of Media gives a clip's length, so the service cannot check that a moment lies within a clip. |
| An erasure that arrives refused | The coordinator's computer dropped the text when she erased it. The replay that the refusal starts there drops the erasure's row and the mark and brings the text back, so every computer shows the text. |
| A message that arrives refused | The message's row keeps `counted` at 0, and the first refusal stands when the waiting copy is handed again. The conversation leaves such a message out, `get_last_message` still gives it to its author, and another task builds the act that counts it later. |
| An erasure with no reason | The constructor of `MessageErasure` refuses a reason that holds no word ([C9 of D-1066](../decisions.md#rules-of-the-code)). |
| The backups | Media reads the erasure's own row through its view of the messages, so `ErasedTextNotes` only checks that the row exists ([D-958](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A call that breaks the screen's guarantee | `erase_message_text` refuses a text that is already erased, and `open_field_messages` refuses a field that is Final or that she showed before, both with `InvalidInputError`. The contracts leave each to the screen (P4 of each), so the refusal is a guard against a second record for one act. |
| Where the refusal of a shown field lives | `FieldOfASequence.refuse_unless_hidden_from` holds it, and only `open_field_messages` calls it. `open_for` stays free for the three acts that show answers ([C10 of D-1066](../decisions.md#rules-of-the-code)). |
| The reason of an erasure | The reason travels to every computer beside the mark, but the check of [D-1011](../decisions.md#phase-2-requirements-september-to-november-2026) reads only a message's text. A coordinator who copies the erased number into her reason would spread it again, a point for the planner ([D-1114](../decisions.md#how-the-coding-runs)). |
| Review work | `open_field_messages` writes one `ShownField` that closes no answers. The handler of the shown fields adds her to the field's `shown_by`, marks her later answers on the field not blind ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-782](../decisions.md#phase-2-requirements-september-to-november-2026)) and sets the locks of her answers on the sequence from the rows; the queries of review work read the rows of `shown_field`. |
| The lock of her answers | The opening locks every answer of hers on that sequence, at once on her computer and until the arrival check refuses it, as the model derives it ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). The lock is a function of rows that every handler of an opening or of a shown field sets again, so a shown sequence of hers that arrives refused leaves the lock that the opening gave. |
| Private data | Three kinds are refused: an e-mail address, a pair of coordinates and a phone number, and the refusal names the kind found ([UC-45 E6](../use-cases/UC-45.md)). A file number, a station code, a time, a date and a measure pass. |
| Signatures | `write`, `erase` and `open_for` take the trusted time, `reading_barrier_for` takes the person's reading, `ShownField.create` takes the field's row, and `Message.create` takes the answered message by its identifier. |

### What a person reads of a conversation

Nine queries of [UC-45](../use-cases/UC-45.md) read Annotation's own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)) and change nothing. `conversation_reads.py` holds the statements, and `conversation_access.py` holds the rule of who reads the messages about a field. `get_conversation` and `get_message` ask that rule, while the review screen of [UC-16](../use-cases/UC-16.md) and `list_conversation_messages` read messages by rules of their own. The following table gives the queries:

| Query | What it gives |
|---|---|
| `get_conversation` | The counted messages that she may read, oldest first, and how many messages each hidden field holds. Only a coordinator gets the locality's name ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_message`, `get_last_message` | One message, and the last message that she wrote on the sequence, counted or not. |
| `list_answered_doubts`, `list_unreplied_final_doubts` | The flagged fields of an annotator whose flagged rows are all Final, split by whether a reply counts. |
| `get_reading_barrier`, `list_people_who_may_read`, `get_addressee_notice` | Why a person cannot read, who can, and the notice that a person reads once she has answered. |
| `list_ready_replies` | Three fixed Spanish replies that the author may edit before sending. |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| A field kept from her | Its messages are neither shown nor counted, and its doubt leaves her lists ([D-955](../decisions.md#privacy-and-storage)). |
| A coordinator | She reads a field as she reads answers, so a coordinator who is also an expert reads a field that is not Final only after she shows it ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). One who still has to answer the sequence in a batch waits the same way. |
| An expert or a specialist | Each reads a field after answering it ([D-275](../decisions.md#phase-2-requirements-september-to-november-2026), [D-934](../decisions.md#phase-2-requirements-september-to-november-2026)). A specialist must also be named on the field or have answered it as review work, which locks the answer ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026), [D-504](../decisions.md#phase-2-requirements-september-to-november-2026), [D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| An annotator | She reads the field that she flagged once every row she flagged is Final, and only after a reply counts ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A coordinator who reads no field | `get_conversation` still answers with the counts, since [UC-45 V8.1](../use-cases/UC-45.md) shows them. Any other person who reads no field gets `ConversationNotReadable`. |
| Who gets the counts | Coordinators, experts and specialists get one count for each field that they may not read yet, 0 included. A person who only annotates learns nothing about other fields ([D-275](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Her own message | The author reads it even where the field is hidden from her. A person with no role in force reads nothing. |
| A message that waits | `message.arrived` stays empty until the record arrives, and the screen shows «por enviar» ([D-370](../decisions.md#records-and-trust)). An erased message never waits. |
| Who may be named | `list_people_who_may_read` names the active people whom `write_message` accepts, a shorter list than the contract's list of field readers. |
| The ready replies | The first of the three is the Figma's, and no source gives the wording of the other two. |
| A flag that is gone | A replaced, removed or discarded answer lists no doubt, so neither list of doubts names its field. |
| The methods of the sequence diagrams | The domain model has no method for these reads. `conversation_reads.py` selects the rows, and `conversation_access.py` says who reads them. |

No task has built the following parts of [UC-45](../use-cases/UC-45.md). The scenarios of V1, V7, V9 and E2 stay pending, while the main flow passes because its binding writes the lock by hand:

- Main flow 2: the lock on the answer of an expert or a specialist who reads a field's messages ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). Only review and escalation work locks an answer as it is saved, so an expert who answered in an annotation batch can read the messages and then change the answer.
- V1: the list of a person's unread messages, and the notice that a message names her.
- V7: a backup run that copies the record files and drops an erased text from them.
- V9: the third folder for a message on a restricted field. The outbox files every `Message` in the shared folder today, so the text reaches people whom the field is kept from, which breaks [D-955](../decisions.md#privacy-and-storage).
- E2: the act that counts a record from the list of records not counted.

## How a specialist gives a field back and four more acts reach the queue and the packages

The commands `give_back_field` ([UC-19 E8](../use-cases/UC-19.md)), `doubt_field` ([UC-21 V16](../use-cases/UC-21.md)), `release_prioritised_set` ([UC-20](../use-cases/UC-20.md)), `exclude_person_answers` ([UC-36 V12](../use-cases/UC-36.md)) and `lift_not_public_mark` ([UC-11 V5](../use-cases/UC-11.md)) are built. Each writes records, and a handler derives the rows when the record arrives ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives the records of each command:

| Command | Records of the act | Rows derived |
|---|---|---|
| `give_back_field` | One `GiveBack` with the escalation, the field, the moment and her reason | `give_back`, and the state of the escalation |
| `doubt_field` | One `ReviewQueueEntry`; one `Message` with her words, when she wrote any | `review_queue_entry`, `message` |
| `release_prioritised_set` | One `PrioritisedSet` with the sequences in the order released | `prioritised_set` |
| `exclude_person_answers` | One `Discard` of her counted answers in the role, with the act word `exclude_person_answers` | `discard`, `discard_discarded_answers`, `answer` |
| `lift_not_public_mark` | One `NotPublicMark` for each mark of the medium that is not lifted, which supersedes the record that set the mark | `not_public_mark` |

The service refuses in the following cases, and each refusal writes nothing:

| Command | Check | Exception | Rule |
|---|---|---|---|
| `give_back_field` | An Issued or Being worked escalation of hers still holds the field. | `FieldNoLongerHeld` | UC-19 E4 |
| `release_prioritised_set` | The list holds a sequence, and none twice. | `InvalidInputError` | UC-20 E8 |
| `exclude_person_answers` | The role is expert or specialist, and she gave a counted answer in it. | `InvalidInputError` | UC-36 V12.2, [D-914](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `lift_not_public_mark` | The medium holds a mark that is not lifted. | `InvalidInputError` | UC-11 V5.1 |
| `lift_not_public_mark` | No current answer of the medium's sequence holds a person or a vehicle. | `AnswerHoldsPersonOrVehicle` | UC-11 V5.2 |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| A give-back that counts | It counts when it arrives while its author's escalation, Issued or Being worked, still holds the field. The first record to arrive wins, and a give-back of another author changes no row, since the role matrix admits any specialist to write the type ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| How the field returns | A field that she gave back is held by no escalation, so it needs no other row to be back in the review queue. A later escalation of the same field to her holds it again. |
| How the escalation closes | The escalation closes as Handed back when she gave back every field, and otherwise as Complete at the moment the last field left ([UC-19 E8.2](../use-cases/UC-19.md)). That moment is the arrival of her counted answer or the trusted time of her give-back or of her escalation on, which only a record that arrived and counted gives; a closing by a coordinator or by PACHA never changes. |
| A closed escalation after her answers end | A discard or a removal of her answers leaves it closed at its stamp, and a later answer through it moves nothing ([D-167](../decisions.md#phase-2-requirements-september-to-november-2026), [D-521](../decisions.md#phase-2-requirements-september-to-november-2026)). No record reopens a Complete escalation, a refused escalation of its field changes nothing, and a counted one moves the stamp only earlier, when it shows that the last field left sooner. |
| Answering the last field | A field is left while she has neither escalated it on, given it back nor answered it, and the escalation closes once none is left ([UC-19 E8.2](../use-cases/UC-19.md)). A refused answer and an answer of another person leave the field left, and neither a removal nor her escalation of the field that still waits changes the state, so her computer derives what every other computer derives ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| The entry of a doubt | The entry takes its time from the arrival of its record, and its expert is the record's author, whatever the body says. It waits while the field is not Final, so a doubt on a Final field waits only once the field opens again ([D-1014](../decisions.md#phase-2-requirements-september-to-november-2026), [D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The words of a doubt | The message exists only when `doubt.text` is given. The reason of the doubt is the record's type, so the argument's own reason is not read. |
| The rank of a set | The row keeps the sequences as a list in the order released, and its size follows from it. The set shows on her computer at once, since the contract gives its arrival no rule, and the constructor refuses an empty set or a sequence twice ([C9 of D-1066](../decisions.md#rules-of-the-code)). |
| The act word of an exclusion | The shell tells this discard from the five that come with a batch or an assignment by the word, which the discard handler reads in place of a batch act's mark. The discard then counts by its own arrival, and the consensus rule judges the fields again, so each that leaves Final goes back for the answers it needs ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The answers of an exclusion | They are the person's counted answers whose author role is the role she loses, deleted answers left out. `_find_answers_in_role` keeps its skeleton for the queries that need whole answers. |
| Who lifts | A lift counts only from an author who was a coordinator when it arrived: the arrival check refuses any other author's lift, and `NotPublicMarkHandler` asks the people view again through `CoordinatorsInForce`, as a second guard. The handler takes the reader as a required argument, and a subscriber built with none counts no lift. |
| Order of a lift and its mark | A lift that arrives before the record of its mark writes the lifted row, which that record then leaves as it is. The first lift to arrive keeps its coordinator, so any arrival order gives the same row ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A mark that no answer set | The detector's check of a photo that an expert brought writes a mark whose `set_by` is empty, as A61 allows and UC-49 main-create.2 reads. The handler keeps the row with no setter, and a lift copies the empty setter into its own record. |
| What holds a lift | A current answer of the medium's sequence holds it, and is named, when it names a value of a person or a vehicle, draws a box on a drawn track of one, or set a mark. A track that the detector found holds nothing by itself, since a lift overrides a program's proposal ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The sequence of a medium | `MediaView.sequence_of` reads it from Media's file, and the module reads it through `MediaReads`. |
| Signatures | `Escalation.give_back` and `FieldOfASequence.enter_review_queue` take the trusted time, and the last returns the entry and the message in place of records. `NotPublicMark.lift` takes only the coordinator, since the service stamps the record, and `ReviewQueueEntry.create` takes the field of a sequence, as the class diagram's association A104 gives. |

## How the review screen reads an expert's work

Eleven queries of [UC-16](../use-cases/UC-16.md) read Annotation's own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)) and change nothing. The statements live in `annotation/review_reads.py` and the pure rules in `annotation/reviewing.py`. The review is blind: a result shows a field, why it waits and who flagged it, and nothing of the answers, proposals or conversation until she answers ([D-735](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives what each query reads:

| Query | What it reads |
|---|---|
| `get_next_doubtful_field` | The field that waits for her, with its sequence, media, place, tracks, place in the batch and the other sequences left (main.1, main.2). Her [unsaved work](#how-pacha-keeps-the-work-that-a-reviewer-has-not-saved) on the field comes with it (V5.2, E3.1). |
| `get_adjacent_doubtful_field` | The field before or after another in the batch's own order, answered fields included (V11.1). |
| `get_answer_lock` | Whether her answer is locked, and whether she may still comment or escalate (V12.1, [D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_field_outcome` | Her answer, how the vote stands, the answers still needed and whether the field was Final when she answered (main.4, E6). |
| `get_answered_field` | The outcome, then the proposals, the earlier answers and the conversation that she may read (main.4). |
| `get_escalation_outcome` | Who holds the escalation and what each field waits for, or why a field stayed with her (V13.2). |
| `get_review_progress` | The fields of her review batch that she answered and those she escalated (V6.1). |
| `get_next_blank` | The next disputed or audited blank, with the detector's boxes that the blank overrode (V7.1). |
| `list_review_assignments` | A specialist's open review batches and escalations, each with its time limit (V9.1). |
| `list_broken_consistency_rules` | The rules that her answer would break (E5.1). |
| `get_people_and_vehicles` | The people and vehicles that the tracks of a sequence show, and its media that stay not public (V8.2). |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Fields left for her | A row is left while one of its queue entries waits for an expert, or for a second one on a sensitive species, and she did not answer or flag the row. A field she flagged or answered as an annotator is left for another expert (E2). |
| Not blind | While another expert is active, a field whose answers she showed as a coordinator is not left for her; the only active expert gets it back with `not_blind` true ([E9](../use-cases/UC-16.md), [D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-782](../decisions.md#phase-2-requirements-september-to-november-2026)). `get_adjacent_doubtful_field` lists every field of her work and gives such a field the same mark. |
| Order | A field that she left open comes first (E3.1), then the escalated fields, then the smallest lead, then the identifiers. A field that she set aside comes after them in the order she set it aside (V5.2), and a field whose sequence came back from repair after her assignment was issued comes last (E1.2). |
| Place in the batch | The place follows the camera's order of the sequences, escalated fields first, and never changes while she answers. The total counts every field the batch holds, answered ones included. |
| No neighbour | `get_adjacent_doubtful_field` raises `UnknownIdentifierError` for a field that she does not hold or that has no neighbour, as the contract names no exception. |
| Without the cloud store | With `local_media_only`, a sequence is left only when the local store holds every file of it that can still come (`MediaReads.holds_here`, E4). |
| The place of a sequence | The result carries the station, the date, the time and the 500 m band ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). A station with no altitude has no band, as in `SequencePlace` and `StationPlace`, so the screen shows no height. |
| Held back | `DoubtfulField.held_back` stays empty, since the design names no source for it. |
| Answers still needed | `FieldJudgement.mixes` lists each mix of experts and annotators that makes the field Final, and the service reads them without the waiver of an absent expert, since it does not hand its reader of the experts to that judgement. A Final field lists none. |
| The vote's standing | `RuleStanding` lists each option of the contest that holds the lead back, with its points in millionths, the leader first. A number field names an option by its count, such as «3», and the counts that agree by the count they agreed on, their weighted median ([D-693](../decisions.md#phase-2-requirements-september-to-november-2026)); the Rust vote adds the points, the people and the detector's vote for a blank, so the screen never sums them again ([D-1046](../decisions.md#technology-of-the-modules)). |
| Several values | A field that takes several values shows the options «present» and «absent» of the value that leads by least ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The lead asked | `retirement_threshold` is the lead that the version in force now asks, in millionths, and `agreeing_people` counts the people on the leader ([D-691](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1095](../decisions.md#design-points-fixed-before-the-code)). |
| Final when she answered | The field is replayed with the answers and the versions of the rule that arrived before hers, in the order every computer shares. While her record still waits for its notary stamp, every answer that arrived came before it, so the replay keeps them all ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1095](../decisions.md#design-points-fixed-before-the-code), E6). |
| Her answer | `AnswerView.rank` stays empty, since the file keeps no rank. An answer that kept no role shows as an annotator's. |
| Proposals | Each proposal carries its model's «sin probar» mark and the detector's threshold at the start of the run that made it, 0.2 while no expert had set one ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026), [D-965](../decisions.md#consensus-and-review)). Another person's recompute stays out ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026), UC-16 main.4). |
| The conversation | A message addressed to another person stays hidden from her unless she wrote it, and a message that arrived refused stays out ([UC-45 E2](../use-cases/UC-45.md)). `MessageView.field` stays empty and `waiting_to_be_sent` false. |
| What an escalation waits for | The person named while she still holds the field, the coordinators' list while the field needs another expert, else the next review batch. A person who cannot receive a field leaves it with her, with the first reason of `refusal_for`. |
| Progress | The count reads every holding of the batch, ended ones too, since her escalation ends the holding of a field. |
| The blank sweep | A blank is a field with a waiting entry of «disputed blank» or «blank drawn for the audit». The least certain comes first, and its overridden boxes are the detector's boxes on the sequence, the surest first. |
| Consistency rules | A count of zero is an Error and a count above the animal tracks of the sequence is a Warning ([D-305](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Names | `PeopleView.display_name_of` gives each name, and it is empty while this computer holds no file of the person. |
| Locked answer | An answer made through a review or an escalation assignment locks when it is saved, at the first handing of its record and again at its arrival ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). She sees the earlier answers at once, and her record may wait a day in the outbox. |
| Lock of the shown fields | Setting the locks again for the shown fields keeps the lock of such an answer. An annotator's answers lock only when she opens the experts' reply ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The queue after her answer | A field stays in the queue and in the review batches that hold it until it becomes Final or the answers that made it doubtful are discarded ([UC-06](../use-cases/UC-06.md) V5). The entry of a flag or of a sensitive species therefore keeps waiting after one expert answers a field that stays Open, so `in_review_queue` is true and a second expert is still offered it. |
| When a flag's wait ends | A flag that a newer answer of its author replaced, or that an absent expert's waiver sets aside, ends the wait ([D-246](../decisions.md#phase-2-requirements-september-to-november-2026), [D-273](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Where the rules sit | The class diagram gives each step a method of `FieldOfASequence`. The code builds each result from rows in `review_reads.py` and `reviewing.py`, as `answering.py` does for UC-02. |

The local API serves each query at its own address and admits experts and specialists ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026), S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The acceptance scenarios of these queries run up to the step whose operation has no body on main. The following table gives where each flow stops and what it waits for:

| Flow | Stops at | Waits for |
|---|---|---|
| [UC-01](../use-cases/UC-01.md) V1 | ««Venado» leads on that field by 4.04 points» | A calibration that learns each person's reliability, since the rule counts a role's starting reliability until then ([D-695](../decisions.md#phase-2-requirements-september-to-november-2026), [D-940](../decisions.md#consensus-and-review)). |

## How an expert corrects a Final field

An expert corrects a Final field through `record_answer`, and the answer names no assignment (I-19, [UC-18](../use-cases/UC-18.md)). The rule then judges the field again with her answer, so a correction may reopen the field or leave it Final. For example, four annotators' «adult» hold 5.55 points on a tapir's life stage, and one expert's «calf» holds 3.48. The lead of 2.07 falls under the 4.18 that the field asks, so the field reopens. The acceptance scenarios of every flow of UC-18 pass.

The following table gives what the code does with a correction:

| Point | What the code does |
|---|---|
| Who may correct | An expert who has not answered the field, on a field that is Final or that waits in the review queue ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026), UC-18 V1). A person whose role can no longer answer the field meets `AnswererLostRole`. |
| A field hidden from her | `record_answer`, `get_field_outcome` and `get_answered_field` refuse a person whom a restricted field does not admit ([D-955](../decisions.md#privacy-and-storage), UC-18 V5). The refusal is `InvalidInputError`, and PACHA writes nothing. |
| A field that she answered | A person answers a field once ([D-338](../decisions.md#phase-2-requirements-september-to-november-2026)), so `record_answer` refuses her with `AnswerLocked` and `get_answer_lock` says that her answer is locked. An answer that she gave as an annotator closed with her assignment, so it locks too, except while an open review batch or escalation of hers holds the field (UC-18 E5). |
| An answer of hers that arrives first | An answer that she gave on another computer may arrive before her correction of the same field. The correction then does not count, with the reason «given after her answers closed». |
| An answer discarded later | PACHA compares a correction with what was Final at its arrival, so a later discard of an answer that counted then ends no wait for another expert ([D-184](../decisions.md#phase-2-requirements-september-to-november-2026), [D-967](../decisions.md#phase-2-requirements-september-to-november-2026), [D-996](../decisions.md#phase-2-requirements-september-to-november-2026)). The column `discard.arrived_stamp` tells until when each answer counted. |
| Work that closed | A person whose assignment on the field was reassigned, handed back or cancelled meets `AssignmentNoLongerOpen`, and so does one who gave the field back. An expert who escalated the field on may still correct it. |
| No assignment and no correction | Anyone else who holds nothing meets `InvalidInputError`, as a specialist does, or an expert on an Open field that does not wait in the review queue. So does an expert whose take of the review batch that holds the field has not arrived yet, because that batch takes no answer before the take counts ([UC-01](../use-cases/UC-01.md) E9). |
| Her own copy | While her record waits, `get_field_outcome` shows her the vote with her correction counted, and no stored state changes ([D-370](../decisions.md#records-and-trust), UC-18 V8). |
| A correction that disagrees | A correction disagrees when it differs from what was Final at its arrival, and the field then waits in the review queue as «answers disagree» until another expert or a specialist answers after it ([D-184](../decisions.md#phase-2-requirements-september-to-november-2026), [D-996](../decisions.md#phase-2-requirements-september-to-november-2026)). While no other expert whom the field admits may answer, it waits on the coordinators' list instead ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Fields that depend on the species | The count, the sex, the life stage and the individual count as Final only while the species is Final ([D-510](../decisions.md#phase-2-requirements-september-to-november-2026), [D-865](../decisions.md#phase-2-requirements-september-to-november-2026)). Their answers keep their votes, so the same values become Final again. |
| Another species | Once an expert names another species, an answer that names an individual of the earlier one counts no more for the vote, a deletion, a merge or the pending sequences (UC-18 V4). The individual then waits in the review queue as an individual to confirm. |
| Restricted field | A field that not every member reads becomes Final once enough people agree ([D-955](../decisions.md#privacy-and-storage)). A doubt, which an annotator's flag or «unknown» raises, keeps it Open until an expert or a specialist answers it ([D-246](../decisions.md#phase-2-requirements-september-to-november-2026), [D-564](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Notices | The Desktop shell tells the coordinators, and the authors who may still see the field, that a correction reopened it, as [the shell's notices](desktop-shell.md) say ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## How a coordinator changes the consensus rule

A coordinator signs a new version of the rule with `update_consensus_rule` (UC-37 main.3). The command refuses a value outside its range and names the parameter with its range ([D-700](../decisions.md#phase-2-requirements-september-to-november-2026)). The command also refuses a change over a version that no longer rules, and a sensitive species that a list gives as Vulnerable or worse and that she leaves out ([D-696](../decisions.md#consensus-and-review)). Otherwise the command writes one `ConsensusRule` record.

The pure ranges live in `src/pacha/annotation/consensus/ranges.py`, and the handler and the reader of the version in force live in `src/pacha/annotation/rule_records.py`. A version rules from its arrival until the next version's arrival ([D-371](../decisions.md#records-and-trust), [D-1095](../decisions.md#design-points-fixed-before-the-code)).

A version's arrival judges every field of its organisation again ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). Each arrival of a field reads its answers under the version in force at that arrival, and the version's own arrival reads them again under its values, its sensitive species included. Example: three annotators make a field Final under version 1, and version 2 asks four people, so the field reopens at version 2's arrival and asks one more answer. A field made Final under the waiver of an absent expert stays Final under a stricter version until an expert answers it ([D-947](../decisions.md#phase-2-requirements-september-to-november-2026)). `FieldStates` in `src/pacha/annotation/consensus/field_states.py` reads every version with its arrival, and the arrival that made a field Final may be a version's, which the draw of the random check then reads ([D-1085](../decisions.md#design-points-fixed-before-the-code)).

The following table gives the points that the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| A range that reads another value | The sensitive target, the detector's vote and the answers before the experts read the value they depend on. While that value lies outside its own range, they read the version in force: a typed target of 1.2 leaves the detector's range at 0 to 1.472219 points, the half of 0.95's points. |
| The detector's vote | `ConsensusRule.create` rounds the vote to whole millionths of a point, and the record's body carries it as the integer `detector_blank_weight_millionths` ([D-1044](../decisions.md#technology-of-the-modules)). The range check compares millionths too, so no computer's floating point decides the edge. |
| A number field's open end | A field created without a highest value keeps an open upper end, which `NumberFieldLimits` holds as infinity and the body writes as null ([D-803](../decisions.md#phase-2-requirements-september-to-november-2026)). NaN and every other infinity lie in no range. |
| The species that stay sensitive | A species counts as listed when the version in force or her entry gives it Vulnerable or worse. A coordinator who lowers its categories therefore takes it out of the sensitive species in a later version. |
| A species sensitive by hand | Each version keeps a setting for every sensitive species, one without threat categories included ([D-1000](../decisions.md#phase-2-requirements-september-to-november-2026)). When a version comes into force, `species.sensitive` of each species of the organisation follows that version. |
| A species' mark at its arrival | A species' value may arrive after the version that lists the species, so the arrival of a field's values marks the organisation's species by the version in force too. Every computer and every replay, which rebuilds the species from their records, therefore give the same mark (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Two changes over one version | The first to arrive counts. The other keeps no row in `consensus_rule`, and its record stays in the history ([D-370](../decisions.md#records-and-trust), [D-698](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The attributes of a version | `ConsensusRule` keeps the class diagram's 18 parameters in `values`, the `RuleValues` that give version 1 its defaults, so the record, the table and the defaults share one list of names. Its arrival, span in force and ruled organisation exist only as the columns `arrived_at`, `in_force` and `organisation_ruled` of `consensus_rule`, written at the arrival, which the signed version cannot know. |
| The replaced version | The body names it by number, since version 1 has no record of its own: the founding record carries it ([D-1098](../decisions.md#design-points-fixed-before-the-code)). At the arrival, the replaced version stops ruling and its span ends at the new version's stamp. |
| A setting that her version leaves out | At its arrival, her version copies the range of each number field, and the number of agreeing answers of each restricted field, that her parameters leave out; the row «A lifted restriction» gives the case of a lifted one. A field's `NumberFieldSetting` record that arrives after her version stays with the version that it names, so that field has no range under her version, even on the computer where the record waited. |
| The species groups | An entry of `accepted_ranks` gives a group whole, with its name, its accepted rank and its species, and an entry without an identifier forms a group (the arbiter's ruling of 22 December 2026, which the planner may reopen, [D-1114](../decisions.md#how-the-coding-runs), [D-294](../decisions.md#phase-2-requirements-september-to-november-2026), [D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). Each version keeps its own groups, so a later version moves neither the moment a field became Final nor the draw that reads it ([D-1095](../decisions.md#design-points-fixed-before-the-code)). |
| The rules of the groups | Every group has a name, no two groups share one, a formed group keeps its name, and no species stands in two groups (C44, A67). `SpeciesGroups` in `src/pacha/annotation/species_groups.py` checks these rules for the command, the preview, the warning and the arrival, and refuses a broken one with `InvalidInputError`. |
| A group that her version leaves out | The group passes on with its name, its accepted rank and its species, except a species that her version places in another group. No act deletes a group. |
| A group or a species that the organisation lacks | The command, the preview and the warning refuse it with `UnknownIdentifierError`. The version in force holds every group that a counted version formed, and a species that it places counts as known although its value has not arrived yet. |
| The species of a group | `species_in_group` keeps one row for each version and species, and `species."group"` follows the version in force, also when the species' value arrives after that version (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `get_consensus_rule` leaves out a species that is no longer on the list. |
| Two groups of one name from two computers | Two coordinators may each form a group of one name over the same version, and a third version may stand over the change of the two that lost ([D-698](../decisions.md#phase-2-requirements-september-to-november-2026)). The third version counts, and the group in force keeps its identifier and its name and takes the accepted rank and the species that this version gives (C44), a choice that the planner may reopen ([D-1114](../decisions.md#how-the-coding-runs)). |
| A body whose groups break a rule | A body that breaks a rule by itself gives no version. Over the groups in force, only a body that another program wrote can still break a rule, by giving a formed group another name, and its version changes no row. |
| A field's later record | A field's handler rewrites only the number field settings that the field's own records gave, so a version's setting survives a later rename of the field. |
| Accepted proposals | The version sets `accepted_in` and the state Accepted on each proposal she accepted, unless a version took it in or a counted rejection arrived before it (A209, I-75). A replay clears the proposals and derives them again from their records in arrival order. |
| A rejected proposal | `reject_threat_category_proposal` refuses a proposal that is no longer Pending, and otherwise writes a `ThreatCategoryProposal` record that supersedes the proposal's record and carries the whole proposal with her reason ([D-580](../decisions.md#records-and-trust), UC-37 V3). The first rejection or accepting version to arrive decides, and a later rejection stays in the history, not counted ([D-370](../decisions.md#records-and-trust)). |
| Who may reject | A rejection counts only when its author was a coordinator of the proposal's organisation at its arrival, as the people view gives it ([D-1038](../decisions.md#technology-of-the-modules), UC-37 P1). The arrival check refuses an expert's rejection first, so the test of the proposals' handler is a second guard. |
| Her rejection that waits | Her computer shows the proposal Rejected at once ([D-577](../decisions.md#records-and-trust)). A version that arrives first takes the proposal in and clears her reason; `src/pacha/annotation/proposal_states.py` derives the state from the kept rejections and `accepted_in`. |

The following example shows what a group changes. A version asks for 0.95 of certainty, which is 2.944 points, and for two agreeing people. Two annotators answer «deer». While the deer stands in no group and no figure is learned, each annotator counts at 0.80, so they lead by 2.773 points, 94.1% sure, and the field stays Open.

A coordinator then forms the group «Deer», and the next calibration learns 0.84 for one annotator and 0.90 for the other in that group ([D-715](../decisions.md#phase-2-requirements-september-to-november-2026)). On another sequence, the same two answers lead by 1.658 + 2.197 = 3.855 points, 97.9% sure, so the field becomes Final at the second answer. A third annotator agrees later. A version that moves the deer to a group without learned figures counts the three at 0.80, 4.159 points: the field stays Final, and the second answer remains the moment it became Final ([D-1095](../decisions.md#design-points-fixed-before-the-code)).

## How the rule page reads the rule and the effect of a change

Seven queries serve the rule page of [UC-37](../use-cases/UC-37.md), and each reads only Annotation's own file and the people view, except `get_rule_preview`. That query also reads the Field register's file, through `StationView.positions_under` ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `get_consensus_rule` gives the version in force with its signer, its time and each value it changed from the version it replaced, a number of a field's setting among them. Each species group comes with its name, its accepted rank and its species. `list_rule_parameters` gives each parameter with its value, default, definition, effect and range ([D-692](../decisions.md#phase-2-requirements-september-to-november-2026)). `list_range_violations` runs the command's own range check. `get_species_threat` and `list_threat_category_proposals` read the species table and the pending proposals ([D-946](../decisions.md#phase-2-requirements-september-to-november-2026)).

`get_rule_preview` gives, for each of five cases, the mixes of agreeing annotators and experts that make a field Final under the values a coordinator is setting ([D-945](../decisions.md#phase-2-requirements-september-to-november-2026)). At a target of 0.975 and two agreeing people, an ordinary species needs three annotators, 98.46% sure, or one expert beside one annotator. The pure rule is `src/pacha/annotation/consensus/finality.py`, and it asks the vote's own `Demand`, so the page and the vote agree.

The effect judges every field of the organisation as if the version being set arrived now, after every version and calibration, a place that `src/pacha/annotation/consensus/proposed.py` gives it ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). The version then reads the calibration in force at its own animal and blank weights, as a signed version would ([D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). `get_rule_feasibility_warning` judges the same way and counts the fields that would wait ([D-697](../decisions.md#phase-2-requirements-september-to-november-2026), [D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). Both live in `src/pacha/annotation/rule_effect.py`.

The following table gives the points that the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Which mixes a case lists | One mix per count of experts, from none upwards, when it takes fewer people than every mix with fewer experts. Two experts are therefore no mix of an ordinary species at 0.975, since one expert and one annotator are as few. |
| Cases of annotators only | A sensitive species' species while no expert is active, which waives the experts ([D-947](../decisions.md#phase-2-requirements-september-to-november-2026)), and a blank, whose minimum UC-37 states in annotators beside the detector's vote ([D-978](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A sensitive species' count, sex or life stage | The case asks the sensitive target and no expert, as the scenario of the main flow gives it. |
| One disagreeing annotator | Further annotators while the field's answers, the disagreeing one among them, stay below the answers before the experts, and experts once they reach that number; a case of annotators only counts annotators. An animal answer on a blank asks 1, the expert of the blank review ([D-277](../decisions.md#consensus-and-review)). |
| Shown percents | `sureness` rounds the probability of a lead down to four decimals, so three annotators show 0.9846 and never 0.985. |
| A held batch's need | A held batch needs as many people as its neediest asked field takes: those who answered it, a discarded answer aside, and the further agreeing annotators that its vote takes, none once it is Final ([D-541](../decisions.md#phase-2-requirements-september-to-november-2026)). A field with no arrived row yet takes what an unanswered ordinary species takes, as the batch's limit counts it. |
| A held review batch's need | A review batch follows the same rule over the doubtful fields that it still holds, with the experts and specialists who answered each and the further experts that its vote takes ([D-545](../decisions.md#phase-2-requirements-september-to-november-2026), [D-690](../decisions.md#phase-2-requirements-september-to-november-2026)). An annotator who answered before a field went to the experts fills none of its places. |
| A held batch's people | A batch is held while a person whose take arrived works it through an Issued or Being worked assignment ([D-518](../decisions.md#phase-2-requirements-september-to-november-2026)). Its people are the holders of its Issued, Being worked or Complete assignments whose takes arrived, each counted once ([D-901](../decisions.md#phase-2-requirements-september-to-november-2026), [D-370](../decisions.md#records-and-trust)). |
| Which held batches are listed | Only a batch whose need the values change is listed, with `people_difference`, its need under the new values less its people ([D-690](../decisions.md#phase-2-requirements-september-to-november-2026)). Above 0 it needs more people, and below 0 it holds more than it needs. |
| Assignments that become Complete | An open assignment completes when each sequence it covers is complete in its batch or answered by its person, the rule that completes an assignment on arrival (`batch_records.ASKED_FIELDS`); it is listed when that rule holds only under the new values ([D-690](../decisions.md#phase-2-requirements-september-to-november-2026)). A take, a field or an answer whose record waits for its arrival does not count yet ([D-370](../decisions.md#records-and-trust)). |
| A review batch's assignments | None is listed, although PACHA completes on arrival a review assignment that the new values leave with nothing to answer. The preview reads the sequences that a batch holds, and a review batch holds doubtful fields instead ([D-545](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A judge of a version being set | `FieldStates.derive` refuses to write a state while its instance judges under the version being set, because only a signed version is a rule ([CE-6](../use-cases/common-exceptions.md#ce-6)). |
| Fields that an accepted rank ends | The preview judges every field with the species groups in force and puts those of the proposed version over them, because a signed version passes on each group that it leaves out. A field whose genus is Final therefore enters `becoming_final` when she accepts the genus ([D-702](../decisions.md#phase-2-requirements-september-to-november-2026)), and a group that she left out takes no field out of Final. |
| A group being formed | The preview judges its species in the new group. No calibration holds a figure for that group yet, so each person counts there at her role's starting value ([D-695](../decisions.md#phase-2-requirements-september-to-november-2026), [D-722](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Sequences done changing | `sequences_done_changing` lists each sequence that a changed group or accepted rank would complete or reopen, with its batch ([D-702](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence that her other values alone would complete or reopen stays out, and so does one that no open annotation batch holds or freed as complete. |
| A row of a deleted field | The record of a sequence's field may arrive after the field's deletion, and PACHA keeps the row ([D-370](../decisions.md#records-and-trust)). No open batch asks a field once its deletion arrived ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)), so the row decides nothing and the preview may list the sequence as done. |
| A row of a field that this computer lacks | A batch and a row may arrive before the creation of the field that the batch asks ([D-370](../decisions.md#records-and-trust)). No rule judges the row until the creation arrives, so the preview counts it as Unannotated and does not list the sequence as done. |
| The effect's empty parts | Boxes stay empty until a task builds the box vote, and number fields ended by a narrowed range until the vote reads the range. |
| The effect's stations | `stations_changing` lists each station that a species joining the sensitive ones would take from about 1 to about 11 km, as the Field register's `StationView.positions_under` gives it. A species that leaves changes no station ([D-949](../decisions.md#privacy-and-storage)), so its protected stations are listed at about 11 km before and after, for the page to say that they stay (UC-37 E5). |
| Each station once (the arbiter's decision of 23 December 2026, reopenable, [D-1114](../decisions.md#how-the-coding-runs)) | A station that another sensitive species protects already changes nothing when a species joins, so the list leaves it out. When one species joins as another leaves, a station of both appears once. |
| The feasibility warning | Annotators alone fail when the ordinary case needs more annotators than are active; every field not Final under the new values then waits for an expert. A sensitive species fails when no mix of its case fits the active people, and each species field that names it waits on the coordinators' list while an expert is active, or for an expert while none is. |
| The warning's range check | `get_rule_feasibility_warning` runs the preview's range check first and refuses a value outside its range with `ParameterOutsideRange`, which its contract does not name, because the vote cannot read such a value (UC-37 E1, [D-700](../decisions.md#phase-2-requirements-september-to-november-2026)). The local API therefore answers with the refusal instead of a server error. |
| Who counts as active | `PeopleReads.get_active_people` gives the people; a person with an expert's or a specialist's grant counts once, as an expert, and a coordinator counts as neither ([D-1038](../decisions.md#technology-of-the-modules)). |
| The species' categories | `get_species_threat` reads the setting of the version in force and the species row's mark, since a `Species` holds no category. It reads the row in the service, where the internal sequence diagram calls `_find_species` and `Species.threat`, because both keep their skeleton bodies. |
| A proposal's time | The proposal's identifier starts with its record's trusted time, so the list gives that time to the millisecond and runs from the oldest proposal ([D-580](../decisions.md#records-and-trust)). |

`get_late_acts_effect` stands beside `get_rule_preview` and gives the same `RuleEffect`, for answers in place of rule values. The query shows a coordinator which fields would become Final or stop being Final if a group of late acts counted, before she [counts or leaves the group](synchronisation-and-membership.md#how-a-coordinator-counts-or-leaves-the-acts-that-arrived-too-late) ([CE-7](../use-cases/common-exceptions.md#ce-7)). A message casts no vote, so a group of messages gives an empty effect. The arbiter decided the contract on 24 December 2026, reopenable, and S-LATE-ACTS (#1011) writes the body ([D-1114](../decisions.md#how-the-coding-runs)).

## How an annotator draws boxes and shapes the tracks of a sequence

The box commands of [UC-02](../use-cases/UC-02.md) V1, V7, V9 and V14 are built, with `close_guide` of V18. A box with no track starts a new animal, and every box belongs to her answer on the animal's «Tipo de observación» field, which her first box opens with no value ([D-802](../decisions.md#phase-2-requirements-september-to-november-2026)). Each command checks her assignment first, as the answers do, and each refusal writes nothing. The following table gives the records of each command:

| Command | Records of the act |
|---|---|
| `place_box` | For a new animal, one `Track` and one `FieldOfASequence`; her empty `Answer` when she has none on the field; one `BoundingBox` of kind placed ([D-469](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `delete_boxes` | One `RemovalRecord` per box within the reach; for the whole animal, one per answer of hers and one per span of those answers ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `give_stretch`, `join_tracks` | A new animal and her empty answer where needed, then one new version of each moved box, which supersedes the one it replaces. A join may add her passed answers, and an animal left without her boxes adds the removals of the rules below. |
| `fill_stretch` | One `RemovalRecord` per box of hers strictly between the two ends, and one `StretchRefill` record that names the stretch, which Models and datasets answers with the filling model ([FF1](models-and-datasets.md#how-the-filling-model-follows-an-animal-and-checks-a-reference-photo-uc-02-v1-v7-v14-uc-49)). |
| `close_guide` | No record; the local work store keeps the mark on this computer. |

The author's computer shows each act at once. At the arrival, a box record counts only while the assignment of its answer is open ([D-370](../decisions.md#records-and-trust)). A box that does not count leaves the module's file, and a removal that does not count hides nothing more. A waiting removal hides the box, answer or span it names through its `removal_record` row, as a lock's removal does, and a waiting move hides the version it replaces in the same way. A counted arrival then deletes the removed row or the replaced version. A move that does not count deletes only its own version, so the box returns to the answer and track it left only when that version counted. The records of one act arrive in a random order inside their file ([D-1091](../decisions.md#design-points-fixed-before-the-code)), so each box record names its assignment, whose row judges it, and a counted answer removal ends that answer's boxes and spans.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Frame order | Frames follow the camera's order of the sequence's media, then the instant into a clip. `MediaReads.media_order` reads Media's view by time, then by file name ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Gap | A clip's step is the smallest time between two of her boxes on it, since the design gives no frame rate. A longer time, or a skipped medium, is a gap that ends the reach «from this frame on». |
| Kind of a drawn track | A new track counts as an animal until her answer to «Tipo de observación» says otherwise ([D-288](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Guide mark | `LocalWorkStore.mark_guide_closed` keeps it, since the class diagram's people view only reads ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `LocalWorkTables` keeps each person once in the table `closed_guide`, which no replay clears. |
| Her boxes only | The commands change the boxes of her current answers; a proposal's boxes stay. |
| Signatures | `Track.create`, `move_boxes`, `BoundingBox.create`, `move_to`, `Answer.draw_box`, `FieldOfASequence.place_box` and `open_answer` take the trusted time, and `Answer.time_taken` is empty on an answer that a box opens. `_find_type_field` gives the field's identifier, since `ObservationField` keeps none. |
| Rules of a new field | `Track.add_field` and `FieldOfASequence.create` take `AnswerRules`, which hold the observation field with its kind and its values. A new field of a sequence therefore never starts with the rules of another observation field. |
| Delegates | `FieldOfASequence.place_box` takes her current answer and returns the answer it opens with the box, and the service writes their records, since the field holds no answers and only the service holds the computer's key. `Track.remove_answers` writes the removals of her answers and spans itself, because the track keeps them by identifier, so `FieldOfASequence.remove_answers` stays a skeleton. |
| A waiting move | Its `removal_record` row, under the move's identifier, hides the version it replaces until the move arrives. Deleting that version at once would lose whether its own record counted. |
| A removal of a gone row | A removal whose box or span left before it arrived keeps its `removal_record` row unless the arrival check marks it not counted, so every computer keeps the same rows. |
| One box per animal on a frame | Both commands refuse with `FrameAlreadyBoxed`, moving nothing, when the receiving animal holds her box on a frame that the act gives it; a proposal's box never refuses ([D-440](../decisions.md#phase-2-requirements-september-to-november-2026)). Example: Animal 2 holds her box on photo 3, so giving it Animal 1's stretch from photo 2 to photo 4 is refused, while photos 4 to 6 move. |
| Animal left without her boxes | Her answers and spans on an animal end through removal records when a give moves the last of her boxes off it, and on the second animal of every join ([D-440](../decisions.md#phase-2-requirements-september-to-november-2026)). Example: she gives both boxes of Animal 3, which she drew and which holds no other box, so her answers on it end and a `Track` removal ends it; a stretch that holds none of her boxes ends nothing. |
| Ended track | The `Track` removal names her assignment, whose row judges it at its arrival ([D-370](../decisions.md#records-and-trust)). The track's row stays, hidden, with its number, so after Animals 1 to 3 the next animal is Animal 4; a detector's track never ends this way. |
| Label of a join | The first animal keeps her label; when she answered none of its fields, PACHA records her answers of the second on it, with their values, flags and spans ([D-442](../decisions.md#phase-2-requirements-september-to-november-2026)). Example: Animal 2 is her tapir and Animal 1 holds only the empty answer of its first box, so the join records the tapir on Animal 1. |
| How the rules apply | The planner fixed the three rules on 26 November 2026, each reopenable ([D-1114](../decisions.md#how-the-coding-runs)). The track's row keeps no author, so a drawn track whose last boxes were hers counts as hers. |
| Passed answers | A passed answer names no model, since the answer's row keeps only whether she accepted a proposal. Her existing answer on the first animal keeps the moved boxes, as Q6 of `join_tracks` says, and her passed type answer holds them where she has none. |
| Fields of an ended track | Its fields of the sequence stay in the file. The screen's animals, each field's progress, the standings that pick her next sequence, the draw of the random check and the needs that UC-07 lists leave out an ended track, while an annotation batch's open fields and the states of the consensus rule still read its rows. |
| Scenarios | V1, V7 and V14 run to their end over the filling model's real runner. V9 waits for `list_rule_violations`, `count_sequences_left` and `get_current_answer`, and V17 for `get_next_sequence`. |

## How an annotator accepts proposals, clears them and orders her answers

The four commands `accept_proposals`, `clear_proposals`, `supersede_earlier_answer` and `mark_time_estimated` of [UC-02](../use-cases/UC-02.md) V5, V6 and E12 are built. Models and datasets writes the proposals' records in a later task, so a test seeds the proposal rows that Annotation reads. The following table gives the records of each command:

| Command | Records of the act |
|---|---|
| `accept_proposals` | One `Answer` for each field of the sequence whose proposals the acceptance takes, naming the proposals and their models. It carries no time on screen. |
| `clear_proposals` | For each track she drew, the removals of her answers on it and a `RemovalRecord` of the track. The detector's tracks and every proposal stay, and the local work store drops her unsaved answers on tracks. |
| `mark_time_estimated` | A later version of her `Answer`, which supersedes its first record, holds the whole answer and sets `time_estimated`. |
| `supersede_earlier_answer` | For each animal she answered twice, a later version of the earlier `Answer`, which supersedes its first record and names the later answer in `superseded_by`. |

An acceptance takes proposals by scope. One value takes the proposals that name it on one animal and field, from the model it names or from every model. The other three scopes take a field's proposals only when they agree ([UC-02](../use-cases/UC-02.md) E6). Example: the species model and the comparison model both propose a guan for Animal 1, so accepting what agrees gives Animal 1 its answer naming both models. They differ on Animal 2, so she picks one proposal, which names its model, and a second pick replaces the first.

An answer's state is never stored in a record ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). The consensus rule derives Superseded from her newer answer by the time she wrote it, whatever order the records arrived in ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026)). Example: she answers on the laptop at 23:00 and on the desktop at 09:00, and the laptop's record arrives last. The rule keeps the 09:00 answer Current at that arrival, and `supersede_earlier_answer` only adds the record that names it. That record copies the laptop answer's mark, and its refusal at arrival leaves the mark that the counted marking version set.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Agreement | A field of one value agrees when its proposals name one value, whatever their models, so one model's two alternatives take no wide scope and she picks one. A field of several values takes every proposal, since each value votes on its own ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Her own value | On a field of one value, her own answer stays and the acceptance takes nothing there, unless that answer is the empty one that her first box opened or an answer that she accepted earlier, in `accept_proposals` or on her screen before a save ([UC-02](../use-cases/UC-02.md) V5.4). On a field of several values, the new answer keeps her values, the proposals she accepted before and their models, so the accepted behaviour joins the ones she marked. |
| Nothing taken | A wide scope that takes nothing writes nothing and does not refuse. One value that no proposal names is refused as an unknown identifier, since the screen offers only existing proposals. |
| First act | `accept_proposals` records no opening of the assignment, since its contract lists no such postcondition; the next `record_sequence_answers` does. |
| Versions | A version supersedes the answer's first record and holds the whole answer, so a handler finds the answer without a chain. A version writes no row of the answer: the first record alone makes the rows and names the author, so a version that arrives first cannot decide who wrote the answer, and a version from another person changes none of the answer's rows in any arrival order ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Models | `answer.accepted_from` keeps the models that the answer's first record names, since a save names the model of an accepted value and no proposal. A version, a new acceptance that keeps a saved value and the screen's read of her answer use them, so neither the history nor the screen reports an accepted value as her own choice ([UC-02](../use-cases/UC-02.md) V5.4). |
| Marks | `answer_marking` keeps each version that marks an answer with its author and its verdict, and the answer's mark stands while a version of the answer's own author is counted or still waits. A refusal therefore takes back only a mark that no other version holds, in any arrival order ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Marked answers | The call names a field and no track, so every Current answer of hers on the field whose record has not arrived gets its mark, and an answer already marked gets no second version. |
| Two answers | P4 of `supersede_earlier_answer` reads two answers on one row of the field, since a save writes one answer for each animal; each animal that she answered twice gets its own version in one act, and the command refuses when no row holds two answers or one row holds more than two. Two answers with the same time are ordered by identifier, which starts with the trusted time of the record ([D-580](../decisions.md#records-and-trust)). |
| Drawn tracks | The track's row keeps no author, so a drawn track counts as hers when she holds a box on it and no other person's box lies on it. |
| Signatures | `Answer.supersede` takes the later answer, `BatchAssignment.accept` takes her current answer and the time and returns none where her own value stays, and `Answer.accepting` writes the answer of accepted proposals. `Proposal` is a data class, and `FieldOfASequence` holds its `proposals`. |
| Lists | `_find_tracks_drawn_by` and `_find_answer_of` return lists, since a track holds mappings and a call may mark several answers. |
| Reads | `get_current_answer` and the other reads of her answers do not yet leave out an answer or track that a waiting removal names, so after `clear_proposals` they still show her old answers until the removal arrives. An answer that mixes her values with accepted ones reads every value as accepted. |
| Scenarios | E12 passes. V6 waits for the blank answer that `record_sequence_answers` refuses, and E6 waits for the merged proposal that names both models. |

## How a sequence in repair or withdrawn leaves the work of its batch

Annotation reacts to two of Media's record types, because nobody answers from damaged media ([D-301](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence is in repair while one of its media is unreadable, or is gone and a repair named it: its batches still hold it, but it counts among no one's work. A withdrawn sequence leaves every batch that holds it ([D-302](../decisions.md#phase-2-requirements-september-to-november-2026), [D-537](../decisions.md#phase-2-requirements-september-to-november-2026)). The handlers live in `src/pacha/annotation/media_records.py`. The following table gives each reaction:

| Media's record | Written by | Reaction | Rows |
|---|---|---|---|
| `CardMedium` with the file unreadable, or of a repair that names a gone file | `send_sequence_to_repair`, `send_track_to_repair` ([UC-02](../use-cases/UC-02.md) E1.2, [UC-48](../use-cases/UC-48.md) E7.2) | The sequence enters repair, and `_open_fields` leaves it out of each batch's work, so a take skips it. `get_next_sequence` and `count_sequences_left` leave it out through `OwnStanding.is_left`, and `get_next_doubtful_field` through `HeldRow.in_repair`. | `medium_file_state`, `sequence_repair` |
| `CardMedium` with the file available or lost, or of her decision on a gone file | `restore_from_backup`, `mark_medium_lost`, `change_file_state` ([UC-14](../use-cases/UC-14.md) V5.2, E13.2; [UC-10](../use-cases/UC-10.md) V7.1) | Once the sequence waits for no medium, it returns, and `returned_at` keeps the time of the record that ended the repair. | `medium_file_state`, `sequence_repair` |
| `Sequence` with `withdrawn` 1 | `mark_medium_lost`, `remove_sequence_from_batch` ([UC-02](../use-cases/UC-02.md) E14.2) | Each membership of the sequence closes at the withdrawal and keeps the reason «withdrawn from annotation». Each held field of the sequence closes at the withdrawal too. | `sequence_withdrawal`, `batch_membership`, `held_field` |

Each of these acts counts once its record arrives ([D-370](../decisions.md#records-and-trust)), so a handler acts only on a record that arrived and counts. A waiting or refused record changes nothing, a second handing finds its facts kept, and a replay rebuilds the same rows ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#design-points-fixed-before-the-code)). The handlers of memberships and held fields free a withdrawn sequence too, so a batch whose record arrives after the withdrawal never holds it.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Kept facts | Annotation keeps one row per counted `CardMedium` record and derives each sequence's repair from its media's rows by time, then by identifier, as [D-371](../decisions.md#records-and-trust) orders two acts, so a later record that arrives before an earlier unreadable one still ends the repair. Media walks the changes of each file by the same rule, so the two modules agree on a photo in repair ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Whole sequence | Repair sets aside the whole sequence in every batch, the fields of its other animals included, since the model derives `Sequence.inRepair` for the sequence. |
| End of the batch | `sequence_repair.returned_at` holds the return time. `get_next_sequence` and `get_next_doubtful_field` place last, in the order they came back, a sequence or a review field that came back from repair after her assignment was issued, whether or not she had kept work on it by then ([UC-02](../use-cases/UC-02.md) E1.2, [UC-16](../use-cases/UC-16.md) E1.2). |
| Return before the issue | A return before her assignment was issued, or in the instant of the issue, keeps the place by the model's doubt, and an escalated field counts the issue of its escalation, not that of her review batch. `returned_during` states that boundary once for sequences and review fields. |
| Kept work | The annotator's unsaved work comes from `LocalWorkStore`, which `set_aside_sequence`, `keep_partial_answer` and Media's commands fill. A sequence that came back holding that work appears once, last, until she [changes it again](#how-pacha-keeps-the-answer-that-she-has-not-saved). |
| File in «Papelera» or erased | A sequence waits in repair for a gone file once a repair names the file, and stops waiting when the coordinator decides on it, or when the file returns. An act that sends a file to «Papelera» sets nothing aside by itself ([UC-16](../use-cases/UC-16.md) E10, [UC-48](../use-cases/UC-48.md) E8; [GF9 and GF10](media.md#how-a-coordinator-sends-files-to-the-recycle-bin-restores-them-and-erases-them)). |
| No return from withdrawal | A later `Sequence` record never brings a withdrawn sequence back, since Media has no act that does. A second withdrawal keeps the time of the first, so a batch whose record arrives later closes at the same time on every computer. |

## How a coordinator assigns, releases and sets the days of the notice

`assign_batch` (UC-07) writes one `BatchAssignment` record for each person named, with the coordinator as author and issuer. The subscriber derives the same rows as for a take and judges both alike at arrival ([D-370](../decisions.md#records-and-trust)). For each person, in a fixed order, the service makes the following checks of the sequence diagram, and any refusal records nothing for the whole act:

1. X1: she is active, holds a role the batch's kind takes, and may see every field the batch still asks. A specialist counts as an expert on a review batch ([D-511](../decisions.md#phase-2-requirements-september-to-november-2026), [D-504](../decisions.md#phase-2-requirements-september-to-november-2026)). The refusal names each hidden field (UC-07 E2).
2. X2: she holds no assignment of the batch that is Issued or Being worked.
3. X3: the batch is neither Cancelled nor Deleted, and no partition lock covers it.
4. X4: she lacks a counted answer on at least one field still open; a discarded answer counts as none.
5. X5: she and the people named before her, in this act or earlier, stay within the batch's limit ([D-541](../decisions.md#phase-2-requirements-september-to-november-2026), [D-901](../decisions.md#phase-2-requirements-september-to-november-2026)).

`release_batch` (UC-07 V9) writes a new `AnnotationBatch` record that supersedes the batch's last one and clears its hold off the offer ([D-265](../decisions.md#records-and-trust)). `set_assignment_idle_days` (UC-07 V7) writes an `OrganisationSettings` record with the whole settings of the organisation. The setting counts once its record arrives; until then the notice keeps the days in force, 14 at the start. A specialist's assignment keeps the time limit of the naming, and anyone else's carries none (postcondition Q6 of `assign_batch`, [D-270](../decisions.md#phase-2-requirements-september-to-november-2026)).

The following table lists what the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Hold of a batch | An Issued assignment holds its batch from the act, before its person opens it, so `Batch.holders` names her at once ([D-518](../decisions.md#phase-2-requirements-september-to-november-2026)). A Complete assignment no longer holds the batch, yet still fills a place of its limit. |
| Fields that X1 reads | X1 reads the fields that the batch still asks. A batch asks a field again once its answers are discarded (UC-07 V3.3), so a field that is Final on every sequence asks nobody. |
| A batch's later version | A version's body names the batch and carries the whole batch, its hold off the offer included. `annotation_batch_version` keeps every later version, and `annotation_batch.record` names the version in force, empty while the first record stands, so the next version supersedes it. |
| Hold of a hand-back | The contract of `hand_back_assignment` creates only a `HandBack` record, so the hand-back's own row in `hand_back`, with the reason «a problem with the media», is the hold of UC-05 V5. `get_hand_back_result` reads the batch's offer with that hold, so a media problem keeps the batch off it. |
| Order of a batch's versions | A version that replaces another, directly or through versions that lost, comes after it. Two rival versions compare by identifier, which starts with the act's trusted time, so the later act wins on every computer in whatever order the records arrive ([D-371](../decisions.md#records-and-trust), [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A release that does not count | The batch shows its last counted version again, and goes back off the offer when the lost release had replaced that version, because only a held batch is released. A release that loses after a later version, or after a rival release of the same version, leaves the batch on the offer. |
| Settings in force | `organisation_settings` holds the version that arrived last, keyed by its record; with no row, the organisation has the starting values of the conceptual model. The stored column `has_active_expert` stays 0 and is no source: the consensus rule applies the waiver of [D-273](../decisions.md#phase-2-requirements-september-to-november-2026) from the people view, as «How a field becomes Final» says. |
| The organisation | The people view's `organisation_of` reads the person's row in Synchronisation's file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Scenarios | `tests/scenario_bindings/annotation/uc_07.py` runs E9 and V7. Two steps of V7 read `list_silent_assignments` and `get_last_answer`, which task #460 binds, so V7 reports pending at them. |

## How a coordinator cancels, deletes, frees, changes or discards a batch

Five commands act on a batch that already exists (UC-06 V2, V6, V8, V9 and V10). Each writes one act as records ([D-265](../decisions.md#records-and-trust)), and the act shows on a computer only once its records arrive as the earliest act on every batch they name that the coordinator's screen had not shown ([D-370](../decisions.md#records-and-trust)). The following table gives each command, the records it writes and what its arrival does:

| Command | Records | What arrival does |
|---|---|---|
| `delete_batch` | An ending record of the batch | The batch becomes Deleted when no assignment that holds it and no answer arrived first ([D-518](../decisions.md#phase-2-requirements-september-to-november-2026)). Its sequences enter a new partition. |
| `cancel_batch` | An ending record of the batch, one `Cancellation` for each open assignment, a `Discard` when the coordinator discards | The batch becomes Cancelled with the coordinator's reason when it is still open and no take arrived first that the coordinator's screen lacked. Each open assignment closes as Cancelled, and the discard stops the answers from counting, so the consensus rule judges their fields again ([D-967](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `free_unanswered_sequences` | `Freeing`; when no sequence is left, also an ending record of the batch and one `Cancellation` for each open assignment | The memberships of the sequences that nobody answered end, with the date and the freeing. Each assignment of the batch then covers the other sequences and becomes Complete when its person has nothing more to answer, and a freeing that leaves no sequence cancels the batch and closes each open assignment as Cancelled ([UC-06 V8.2](../use-cases/UC-06.md)). |
| `change_batch` | New batches with their memberships or held fields and an ending record for each old batch, or a `Freeing` | A split or a merge ends the old batches as deleted and makes new ones with new codes. A move or a take-out keeps the codes and ends the memberships it names ([D-513](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `discard_batch_answers` | `Discard` | Each counted answer of the batch stops counting, stays in the history with the coordinator's reason and may be counted again later; a second discard names only the answers that still count ([CE-7](../use-cases/common-exceptions.md#ce-7), [D-900](../decisions.md#phase-2-requirements-september-to-november-2026)). The consensus rule judges the fields of those answers again, so a field that no longer meets the rule stops being Final. |

The records of one act sort at random in their file ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so each carries the same mark, `act`. The mark holds the following parts:

- `kind`: the kind of act.
- `batches`: the batches that the act names.
- `sequences`: the sequences that a freeing ends.
- `assignments`: the assignments that a cancellation or a freeing closes.
- `answers`: the answers that the coordinator's file held when a cancellation discards, counted or not.
- `seen`: the acts that counted on those batches in the coordinator's file at the time of writing.

The first record that a handler receives judges the act once, from what earlier arrivals left, and keeps the verdict and the batches in `batch_act`. Every other record of the act reads that verdict. `pacha.annotation.batch_acts` holds the pure rule, `pacha.annotation.batch_records` the handlers and `pacha.annotation.batch_parts` the rule for the parts of a split or a merge. A change also makes the batches it creates stand or fall with the act, so a split that loses leaves the old batch and no new one.

A change needs the coordinator's lock, and it is refused at once when the lock is missing, another person holds it or it lapsed ([UC-06 E6](../use-cases/UC-06.md)). A lock lapses 10 minutes after its holder's computer stops answering ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). The change does not end the lock, since the contract writes no removal. Once the coordinator confirms, the screen ends it with `abandon_partition`.

The following table lists what the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Type of the ending record | The contract gives the record the abstract type `Batch`. The code writes it under the type of the batch's kind, `AnnotationBatch` or `ReviewBatch`, with the batch's last record as the record it supersedes and the body keys `cancel_reason` or `deleted_at`, which Synchronisation reads to send a cancellation at once ([D-372](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Waiting records | While a record of an act waits for its stamp, no row changes, because the coordinator's screen shows an act done only once it arrived as the earliest. The new batches, memberships and held fields of a change wait too, so until it arrives the old batch stays open and no sequence sits in two open batches ([I-27](../domain-model/annotation.md#rules)). |
| Earliest act | An act loses to an earlier act that counted on a batch it names, unless the coordinator's screen showed that act. The mark's `seen` lists the acts that counted in the coordinator's file at the time of writing, so the coordinator's second take-out, made after the first arrived, counts, and a split written from a screen that lacked another take-out loses ([UC-06 V9.4](../use-cases/UC-06.md)). |
| A take that arrives before a cancellation | A cancellation, or a freeing that leaves no sequence, loses to a take that arrived first and that the coordinator's screen lacked, as the contract's arrival says: it reads «the earliest act on the batch». The act names no closing for that assignment, which would stay Issued on a Cancelled batch; the other fix, a cancellation that closes every open assignment at arrival, would write a closing with no record of its own. |
| An answer that arrives before a discarding cancellation | Only a cancellation that discards loses to an answer that arrived first and that the coordinator's file lacked, since the discard cannot name it and it would keep counting on a Cancelled batch ([UC-06 V6.2](../use-cases/UC-06.md), [UC-02 E9](../use-cases/UC-02.md)). The mark lists every answer in that file, counted or not, so an answer that arrived not counted before the coordinator wrote does not make the discard lose. |
| A freeing that cancels the batch | The contract's Q5 cancels the batch «as in V6» and lists no `Cancellation`, while V6.2 shows each open assignment closed as Cancelled. The freeing writes one `Cancellation` for each open assignment under its own act, and its mark lists them, so a take that the coordinator's screen lacked refuses the act as it refuses a cancellation. |
| Coverage after a freeing | A freeing that leaves some sequence narrows what each assignment that arrived before it covers, and completes at the freeing's stamp each one whose person has nothing more to answer, since no other task derives it ([UC-06 V8.2](../use-cases/UC-06.md)). A take or a coordinator's assignment that arrives after the freeing covers only the sequences of its record that no counted freeing took from the batch before, and completes at its own stamp when nothing is left for its person. |
| What a freeing reads | A freeing reads only the fields, the answers and the removals that arrived, since a waiting record is on its author's computer alone ([D-370](../decisions.md#records-and-trust), C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Example: an annotator's answer to the last sequence of her assignment waits when the freeing arrives, so the assignment stays open on every computer, hers included. |
| An answer that arrives after a freeing | The assignment of that example stays Being worked once her answer arrives, although nothing is left for her, and she ends the batch herself ([UC-02 V12](../use-cases/UC-02.md)). Its completion on the arrival belongs to the task that builds [UC-02 V19](../use-cases/UC-02.md). |
| Coverage of nothing | An assignment whose every covered sequence was freed keeps its coverage and completes, because an assignment of nothing is no assignment (C9 of [D-1066](../decisions.md#rules-of-the-code)). |
| A take handled twice | A take that its arrival judged keeps its rows and its coverage when its record is handled again, whatever arrived after it. A cancellation or a freeing that came later changed them itself ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Other losses | Every act loses to a batch that is no longer open. A deletion or a change also loses to an assignment that holds the batch and to an answer that arrived first, and a freeing to an answer on one of the sequences it frees. |
| A move into another batch | The contract creates no membership in the receiving batch, so the move writes new memberships there, with the ranks the sequences had, under the same act ([D-513](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Ranks and difficulty | A new batch keeps the rank of each sequence. A proposal carries no difficulty override, as in `accept_partition`, so none passes on. |
| Review batches | A split or a merge carries the held fields, and two review batches merge only when they ask the same fields ([D-513](../decisions.md#phase-2-requirements-september-to-november-2026)). A new batch keeps the group that all the old batches share, else none, and a move or a take-out concerns annotation batches only. |
| Domain signatures | `Batch.delete` and `Batch.cancel` take the trusted time and what the service read, since a domain class never reads the clock ([D-371](../decisions.md#records-and-trust)). `Discard.create` names answers by identifier, and `AnnotationBatch.free` and `free_unanswered` take the memberships as an argument, since the batch keeps only its set of sequences, and `free_unanswered` also takes the open assignments that a freeing of every sequence closes. |
| Parts of a split or a merge | `parts_of` refuses parts that do not hold the sequences of the batches exactly once, a split of fewer than two parts, a merge of fewer than two batches and an empty part. The contract says nothing of the parts, which the coordinator's screen builds, and a part that lost or doubled a sequence would break [I-27](../domain-model/annotation.md#rules). |
| Nothing left to free | `free_unanswered_sequences` raises `ValueError` when every sequence has an answer, and writes nothing. The contract states no such precondition and its Q1 has no guard, but a freeing of no sequence ends no membership and still tells the people who hold the batch. |
| A take-out that empties a batch | A take-out of every sequence of a batch raises `ValueError` that says to delete the batch instead. [UC-06 V9.1](../use-cases/UC-06.md) says only that a move never leaves a batch empty; the code applies it to a take-out too, since a batch is never empty and `delete_batch` ends a batch by its own rules ([D-518](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Refusals | A precondition that the contract states and the caller owns raises `ValueError` and writes nothing; the three rows above add refusals that the contract does not state. A lock that is missing, held by another person or lapsed raises `PartitionLockLapsed`. |
| Scenarios | UC-06 V2, V8, V9 and V10 pass, and V6 waits for the command that counts discarded answers again, as the section on the reads below says. |

## How an assignment closes and how answers are discarded

`hand_back_assignment` (UC-05 main.3) and `hand_back_overdue_assignments` (UC-05 V4.1, UC-19 E5.1) each write one `HandBack` record per assignment. `cancel_assignment` (UC-07 V2.1) writes one `Cancellation` record, and `reassign_assignment` (UC-07 V1.1) writes one `Reassignment` record ([D-265](../decisions.md#records-and-trust)). `pacha.annotation.closing_records` closes the assignment as Handed back, Cancelled or Reassigned when the record arrives, and `closing_counts` states the rule that every closing of one assignment shares: it counts only while the assignment is Issued or Being worked and its batch is not cancelled. The first closing to arrive therefore wins on every computer, and a later one stays in the history, not counted ([D-370](../decisions.md#records-and-trust)). An answer that arrives after the closing stays in the history too, marked not counted with the reason that its assignment closed, and a coordinator may count it later (UC-05 V4). `discard_assignment_answers` (UC-07 V5.1), and `cancel_assignment` and `reassign_assignment` when the coordinator names fields, write one `Discard` record, which stops the person's answers on those fields from counting and keeps them in the history ([D-967](../decisions.md#phase-2-requirements-september-to-november-2026), [CE-7](../use-cases/common-exceptions.md#ce-7)).

The following table lists what the code decides beyond the design ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| A hand-back with no connection | The enforcement point refuses `hand_back_assignment` while the cloud store does not answer, so nothing is recorded and the batch stays with her ([UC-05](../use-cases/UC-05.md) V1). [A silent store](synchronisation-and-membership.md#while-the-store-is-silent-an-act-that-needs-it-saves-nothing) gives the rule. |
| A closing that does not count | The closing writes no row, and the record file keeps it, so `assignment_closing` and `hand_back` name only the closing that ended each assignment. A second handing of a record changes nothing, and a closing that lands late makes the subscriber replay both in stamp order ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| The cancellation of a batch | `CancellationHandler` keeps its own rule, because the act that closes the assignments also cancels their batch. `CancellationRecordHandler` hands a `Cancellation` record that carries the act's mark to it, and one without the mark to the closing rule of one assignment. |
| Cancel one assignment | `cancel_assignment` writes one `Cancellation` with no act mark, and a `Discard` when the coordinator names fields. The cancellation counts while the assignment is Issued or Being worked, so the first closing to arrive wins ([D-370](../decisions.md#records-and-trust)), and the person's other answers keep counting. |
| Reassign one assignment | `reassign_assignment` writes one `Reassignment`, one `BatchAssignment` for the person named ([D-544](../decisions.md#phase-2-requirements-september-to-november-2026)) and, when the coordinator names fields, one `Discard`. The new assignment covers the sequences that the batch holds and has no time limit, since the contract gives none. |
| Which records of a reassignment count | The new assignment carries a mark that names its reassignment and the answers that the act discards. The assignment counts only once that reassignment counted, closed the marked assignment and names the new one as its replacement in the same batch ([D-370](../decisions.md#records-and-trust)). |
| A mark that names no reassignment that counted | A take of a person's own that carries a mark gains nothing. A reassignment that the arrival check refused issues nothing ([D-370](../decisions.md#records-and-trust)). |
| A new assignment that arrives before its reassignment | It waits in its row of covered sequences with its record's body, which no reader of the assignments sees, and fills no place. The reassignment issues it where the reassignment arrived, or drops it when the reassignment's author did not write it or its batch differs ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A reassignment that does not count | When another closing arrived first or the arrival check refused the reassignment, it drops the new assignment that waits for it. A take that arrives after another closing ended the marked assignment loses its rows at once ([D-370](../decisions.md#records-and-trust)). |
| A refused reassignment that arrives first | It finds no new assignment to drop, so the take that arrives later waits for good. Its row of covered sequences keeps it on every computer and in a rebuild, and no reader of the assignments sees it ([D-370](../decisions.md#records-and-trust)). |
| The coordinator's own computer | It holds the take's rows from the moment she acts, and loses the assignment's row when the take arrives and waits for its reassignment. Her file then equals every other computer's and a rebuild, and the person named may be named again ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| The author of the new assignment | The reassignment issues the new assignment only when the reassignment's author wrote the take, which the handler checks when the take arrives first. A take that arrives after its reassignment counts without that check, since the file keeps no author of a reassignment and only a coordinator can write one ([D-370](../decisions.md#records-and-trust)). |
| The discard of a reassignment | It carries the same mark and counts while the replaced assignment still works at its arrival or its reassignment counted. A coordinator's discard counts whatever closes the assignment (UC-07 V5), so a mark on it can only hold it back ([D-370](../decisions.md#records-and-trust)). |
| The place of the person replaced | The reassignment closes her assignment before the new one counts, so she has given her place by then, and a batch with all its people can swap one of them whichever record of the act is handled first. A Complete assignment of hers on the same batch still fills a place ([D-545](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A reassignment with a discard | The command checks the person named on the batch as the discard leaves it, so a field that only the discarded answers made Final is open again, and one that only they kept open, such as by a flag, is Final ([UC-07](../use-cases/UC-07.md) V1.2). `annotation/discard_effect.py` reads an annotation batch that way, and `DoubtRows.held_by` a review batch. |
| What a discard opens | A sequence that the batch had freed as complete returns to it with the field that the discard opens ([UC-43](../use-cases/UC-43.md) Update step 4). |
| Where a discard opens nothing | The person named would find no work on a sequence in repair or withdrawn, or on an animal that was removed beside another one ([D-301](../decisions.md#phase-2-requirements-september-to-november-2026), [D-537](../decisions.md#phase-2-requirements-september-to-november-2026)). An annotator would find none on a sensitive species that waits for the experts either ([D-944](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Doubts that a discard leaves | A flag, a sensitive species and answers that disagree wait as the rule judges the field without the discarded answers. An expert's doubt from an analysis ([UC-21](../use-cases/UC-21.md) V16) and a disagreement of the audit ([UC-47](../use-cases/UC-47.md) V3) come from records of their own, so both wait on a field that the discard leaves open. |
| Doubts on a field that a discard leaves Final | Both waits follow the condition that marks their entries, `RECORDED_DOUBT_WAITS`, so an expert's doubt from an analysis ends ([D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). A disagreement of the audit waits until an answer of an expert or a specialist that the discard spares arrived after the audit, by stamp and then by record identifier ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Waits of the random check that a discard brings | A drawn field waits again when the discard takes away the blind answer that checked it, so a coordinator may name the expert who replaces the author of that answer ([UC-07 V1](../use-cases/UC-07.md), [D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). A draw that the discard starts anew shows only once the discard arrives, so the count may be one place short until then. |
| The preview of a reassignment | `list_refused_people` receives no answers to discard, so the screen may name a person as refused whom the command takes ([UC-07](../use-cases/UC-07.md) V1.2). |
| Checks of a reassignment | The four exceptions run the checks of `assign_batch`, since `Batch` holds their data. A reassignment raises no `BatchNoLongerOnOffer`, since the assignment that it replaces holds its batch ([D-518](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Queries of the diagram left out | The diagram gives the assignment four derived queries: `may_pass_to`, `already_held_by`, `has_nothing_left_for` and `would_exceed_people`. The code does not build them, since `Batch` answers each from the data that it holds. |
| Discard some fields | `discard_assignment_answers` writes one `Discard` that names the person's counting answers on the fields that the coordinator names, and the assignment stays Complete. `DiscardHandler` marks each answer not counted with the reason «discarded by a coordinator», and the consensus rule judges the fields again. |
| Which answers a discard names | The answers of the assignment that count now, on the fields that the coordinator names, in every sequence that the assignment covers (`BatchActReads.answers_on_fields`). `Annotation._answers_on` serves `cancel_assignment` and `reassign_assignment`, so both name the same answers. |
| Fields that a batch asks | The design gives `askedFields` (A92) to annotation batches only, so a review batch asks the observation field of each doubtful field that it holds or held (`BatchActReads.asked_fields`). A field that left the batch stays asked, since the person's answers there stay with the assignment (UC-06 V6.2). |
| A cancellation that loses | When another closing arrived first, the cancellation changes no row, but its discard still stands, since the answers stay after a hand-back and the coordinator asked to discard them ([D-967](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| An answer that the coordinator's file lacked | A discard names the answers in the coordinator's file, so an answer that reached the cloud store before the cancellation and that the file lacked keeps counting. No command discards it later, since `discard_assignment_answers` takes Complete assignments only (P4). |
| Fields named, no answer | `cancel_assignment` writes the `Discard` whenever the coordinator names a field, as Q5 of its contract says, even when the person has no counting answer on it. With no field, `discard_assignment_answers` writes nothing, because the coordinator keeps every field (UC-07 V5.1). |
| Refusals | An assignment that is not Issued or Being worked, or whose batch is cancelled, breaks P4 of `cancel_assignment` and P5 of `reassign_assignment`, and one that is not Complete breaks P4 of `discard_assignment_answers`. Each raises `ValueError` and writes nothing, and a set that names even one field that the batch does not ask raises `InvalidInputError`. |
| Escalations | `hand_back_overdue_assignments`, `cancel_assignment` and `reassign_assignment` close an escalation by the closing rule of a batch assignment ([D-370](../decisions.md#records-and-trust); UC-19 E5.1, E10.1). A field that still waits for the holder returns to the review queue or goes to the person who replaces the holder, and PACHA marks again the fields that nobody is left to take ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A replaced escalation | One `Reassignment` record holds the new escalation, which takes the record's identifier and a new time limit ([D-544](../decisions.md#phase-2-requirements-september-to-november-2026)). The person named receives each field that still waits for the replaced person and that they have neither answered nor flagged, so a field whose doubt has ended stays out (UC-19 E6, E7). |
| The issuer of a replaced escalation | The coordinator is its `assigned_by` (Q8 of `reassign_assignment`), so the reads of what a person escalated leave replacements out. `get_escalation_outcome` follows each replacement to the new holder for the expert who escalated (UC-19 main.2, E10.1). |
| Refusals for an escalation | `PersonMayNotHoldBatch` refuses a person who is inactive, lacks both the expert and the specialist role or may not see a field left, and `PersonHasNothingLeftInBatch` a person with no field to receive (UC-19 E6). A discard of fields is refused, since no batch asks them. |
| Domain signatures | `BatchAssignment.cancel`, `reassign` and `discard_answers` take the trusted time and the answers that the service read, since a domain class never reads the clock or the file ([D-371](../decisions.md#records-and-trust)). `cancel` returns an `AssignmentCancellation` and `reassign` an `AssignmentReassignment`, which hold the closing, the new assignment and the discard. |
| Media and notices | Media reads the assignment's state through `AssignmentView.is_open`, so the batch's media leave the person's computer once a cancellation or a reassignment arrives, and reach the person named ([D-457](../decisions.md#phase-2-requirements-september-to-november-2026)). The [Desktop shell](desktop-shell.md) tells the people of a cancellation and a reassignment, and it tells the other authors and the coordinators of each field that a discard takes out of Final ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| What the notices of an escalation read | When an escalation closes, `assignment_closing.fields_left` keeps the fields that still wait for its holder, by the rule of a replacement, so it leaves out a field that became Final before (UC-19 E5.1, E7). `escalation.settled_by` names the record that left the holder nothing to answer, and stays empty when her own answer, give-back or escalation on took the last field that waited (UC-19 E7.1). |
| Who hands back | The service refuses a person who does not hold the assignment with an invalid input (QA-5), and the handler ignores a hand-back whose author is not the holder. Only PACHA gives the reason «her time ran out» ([D-511](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| PACHA's hand-back | Its record carries the person of this computer's key, read through `PeopleReads.person_of`, since the arrival check refuses an author who does not hold the signing key ([D-580](../decisions.md#records-and-trust)). Before that key's registration arrives, the command writes nothing. |
| Where PACHA's hand-back counts | PACHA's hand-back counts from any author, because a specialist's laptop may stay offline (UC-05 V4), but only when her limit lies before the record's arrival stamp, which no computer's clock decides ([D-371](../decisions.md#records-and-trust)). |
| Time limit | A limit passes strictly after the issue plus its days: an assignment issued on 1 March at 10:00 with 14 days is still hers on 15 March at 10:00 and overdue one second later. The limit of a specialist's escalation counts the same way (UC-19 E5.1). |
| Who calls the command | After each clock exchange that completed, `CoreThread.tick` in `local_api/core_thread.py` calls `Core.hand_back_overdue_assignments`, since a hand-back needs the cloud store ([CE-4](../use-cases/common-exceptions.md#ce-4)). The core passes the act through the enforcement point and reads the trusted time, so it hands back nothing while the store refuses writes or counts as full, or while the core has no trusted time ([D-594](../decisions.md#phase-2-requirements-september-to-november-2026), [D-371](../decisions.md#records-and-trust)). |
| PACHA's hand-back again | An offline computer writes none, since its clock exchanges end Unreachable. Every online computer writes its own hand-back after each completed exchange until the first hand-back arrives, so 12 computers online write at least 12 records, and only the first to arrive counts ([D-370](../decisions.md#records-and-trust)). |
| A Complete assignment | Its hand-back's record changes nothing when it arrives. `get_hand_back_preview` refuses it ([UC-05](../use-cases/UC-05.md) E1). |
| Scenarios | `tests/scenario_bindings/annotation/uc_05.py` runs main and E3 in `hand_back_flows.py`, and V2, V5 and E2 in `hand_back_others.py`. V4 runs up to its third Given, where the specialist's answers are not arranged. |
| Scenarios that wait | UC-05 V5 waits at the hold that a counted hand-back for a media problem puts on an annotation batch, which no merged operation writes. UC-05 E1 waits for `get_answer_summary` and `list_person_answers` of task Q-A6 (#161), and UC-16 E8 runs up to the step that removes the field's clip, which waits for task M-ESCALATE (#510). |
| Who the hand-back tells | The Desktop shell has no reaction to a hand-back record, so the steps «PACHA tells the coordinators» read what the record carries and whether it counted. A hand-back that lost to a cancellation leaves no row, so no notice is owed. |
| Scenarios of UC-07 | V1, V2 and V5 run through `reassign_assignment`, `cancel_assignment` and `discard_assignment_answers`, and wait at the step that tells a person (see the section on what a coordinator needs to assign batches). `open_field_answers` and `open_sequence_answers` have bodies, and the flows call them. |

## How the catalogue of individuals keeps its versions

The commands `create_individual`, `update_individual`, `delete_individual`, `create_characteristic` and `update_characteristic` of [UC-49](../use-cases/UC-49.md) are built. An individual and a characteristic change only by new records, each of which supersedes the version it replaces, so the history keeps every earlier version ([D-265](../decisions.md#records-and-trust), [D-580](../decisions.md#records-and-trust)). The following table gives the records of each command:

| Command | Records of the act | Rows derived |
|---|---|---|
| `create_individual` | `Individual`, version 1, whose identifier is the individual's; one `ReferencePhoto` per photo | `individual`, `individual_characteristics`, `reference_photo` |
| `update_individual` | One `ReferencePhoto` per new photo, one `RemovalRecord` per replaced photo, one `ReferencePhoto` per photo whose best mark changes, then the next `Individual` version | the same |
| `delete_individual` | The next `Individual` version, with its deletion time; the code stays | `individual` |
| `create_characteristic`, `update_characteristic` | A `Characteristic` version with its wording | `characteristic` |

The handlers of `pacha.annotation.catalogue` keep each version in `catalogue_version` and each photo change in `reference_photo_change`, then rebuild the shown rows from them. The following table gives the rules that arrival applies ([D-370](../decisions.md#records-and-trust)):

| Rule | What the code does |
|---|---|
| First change counts | Of two versions that replace one version, the one that arrived first counts, and a version that still waits in the outbox follows the last arrived version ([UC-49 E3](../use-cases/UC-49.md)). The photos of an act count while the act's version counts. |
| Code taken first | A creation counts only when no other individual of the organisation, in any species, took its code by an earlier arrival ([UC-49 E1](../use-cases/UC-49.md), [I-16](../domain-model/annotation.md#rules)). The expert's waiting creation hides once such a rival arrives. |
| Sighting first | A deletion counts only when no sighting and no counting answer that arrived before it named the individual ([UC-49 E2](../use-cases/UC-49.md), [D-286](../decisions.md#phase-2-requirements-september-to-november-2026)). A track is no sighting once the removal of its join or give has arrived, and a waiting answer or removal changes nothing here, so every computer judges alike ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Judged once | Each arrival is judged once, from the records that arrived before it, so a replay in arrival order rebuilds the same rows (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#design-points-fixed-before-the-code)). |

`create_individual` refuses a code that any individual of the organisation holds, a merged or deleted one included (exception X1 of its contract, [I-16](../domain-model/annotation.md#rules)). The species that the class diagram passes to `find_individual_by_code` does not narrow that search.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Version number | Every change makes a new version, photos alone included, so `based_on_version` tells an expert that anyone changed the individual since she read it. |
| Same wording | Two wordings agree when they differ only in letter case, accents' Unicode form or spacing; a wording keeps one space between words ([D-983](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Wording language | A new wording is Spanish until the module reads each person's language. A correction keeps the original language and drops the translations. |
| Kept photo | The photo's medium is a UUID version 5 of the photo's identifier, and the photo's first record carries the file she gave, which Media reads on her computer (task M9). |
| Characteristic rivals | No arrival rule joins two characteristics with one wording that two computers add at once, since the contract names none. |
| Signatures of the catalogue: time | Every method that makes a version takes the trusted time, since a domain class never reads the clock. The parameter is `added_at` in `Individual.add_photos`, `at` in `Individual.delete`, and `made_at` in `Individual.create`, `revise` and `mark_best_photo`, in `ReferencePhoto.mark_best` and in `Characteristic.create` and `reword`. |
| Signatures of the catalogue: act | The photo methods take `act`, the record of the individual's version that the act makes, because the photos of an act count only while that version counts ([D-370](../decisions.md#records-and-trust)). `Individual.add_photos`, `remove_photos` and `mark_best_photo` take `act`, as do `ReferencePhoto.create`, `destroy` and `mark_best`; `RemovalRecord` takes it as an option, set only when it removes a photo. |
| Signatures of the catalogue: identifiers | `Individual.create` and `Characteristic.create` take a `SpeciesId` where the class diagram passes `Species`, since `Species` keeps its skeleton. `ReferencePhoto.create` takes an `IndividualId` in place of `Individual`, because a frozen `Individual` holds its photos, so a photo keeps only its individual's identifier. |
| Signatures of the catalogue: photos | `ReferencePhoto.create` takes the `file` she gave in place of `medium`, which `kept_photo` derives from the photo's identifier (row «Kept photo»). `Individual.mark_best_photo` takes `leaving`, the media that the same act removes, so the act makes no version of a photo it removes. |
| Signatures of the catalogue: values | `Individual.has_changed_since` takes the version number that `IndividualChange` carries in place of a `RecordId` (row «Version number»). `Individual.add_photos` takes a `tuple` and `remove_photos` a `frozenset` where the class diagram has `list` and `set`, as `IndividualChange` holds them. |

## How an expert names an individual and merges two

The commands `record_individual_answer` of [UC-48](../use-cases/UC-48.md) and `merge_individuals` and `undo_merge` of [UC-49](../use-cases/UC-49.md) are built. An answer on the individual field votes for the individual it names. A merge sends the votes and the photos of one code to the other, and its undoing sends them back, so the merge stays in the history ([D-1015](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives the records of each command:

| Command | Records of the act | Rows derived |
|---|---|---|
| `record_individual_answer` | For a new individual, an `Individual` with no code, then the `Answer`, which names the individual, the views she picked and the flank she marked on each view | `individual`, `observation.named_individual`, `answer.picked_views`, `answer_view_flank` |
| `merge_individuals` | A `Merge`, one `ReferencePhoto` per photo of the absorbed individual, then the next `Individual` version of the code kept | `merge`, `individual`, `reference_photo` |
| `undo_merge` | The next `Merge` version, with its undoing time, one `ReferencePhoto` per photo that goes back, then the next `Individual` version of each | the same |

The handlers and the consensus rule apply the following rules on arrival ([D-370](../decisions.md#records-and-trust)):

| Rule | What the code does |
|---|---|
| Vote | An answer votes for the individual it names, and an expert's «not identifiable» is an unknown, which votes like a value ([UC-48 V2](../use-cases/UC-48.md)). A standing merge sends a vote for the absorbed code to the code kept, however many merges deep. |
| Judged again | A merge and its undoing are steps of a field's history at their own arrival keys, as the versions of the rule are, and each judges again the fields whose arrived answers name either individual ([UC-49 V5](../use-cases/UC-49.md)). An answer keeps its earlier vote until the step arrives, so the merge that makes a field Final is the arrival that made it Final, which the draw of the random check reads ([D-370](../decisions.md#records-and-trust), [D-1085](../decisions.md#design-points-fixed-before-the-code), [D-1092](../decisions.md#design-points-fixed-before-the-code)). |
| Merge and the waiver | A merge's arrival and its undoing's are no expert's arrival, so they end no ground of the waiver. A field that the waived flag of an expert's answer left Final stays Final after an undoing that leaves it short of its target, until an expert answers ([D-947](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Waiting merge | A merge that waits in its author's outbox moves no vote, as no other waiting act does. [D-577](../decisions.md#records-and-trust) asks only that the act reach the disk before it shows as saved, which the rows of the catalogue already show. |
| Merge first | A merge counts only when no earlier merge that still stands absorbed one of its two individuals, and neither was deleted before it ([UC-48 E5](../use-cases/UC-48.md), [UC-49 E3](../use-cases/UC-49.md)). The check runs once, at arrival, from what arrived before, and judges only the merge's own record, so its undoing always counts. |
| Photos | A photo shows under the individual that keeps the code of its owner, so the standing merges place every photo, whatever the order of the records. The absorbed individual is Merged while its merge stands, unless a deletion that arrived made it Deleted, and it shows no photo. |
| Counts | Sightings and counting answers that name an absorbed individual count for the code kept, so the code kept cannot be deleted while one stands ([UC-49 E2](../use-cases/UC-49.md)). |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Proposed individual | An answer that proposes a new individual saves an `Individual` with no code, in the species that the animal's species field settled on, and the answer names it. The code and the first reference photos come when the field becomes Final on it ([UC-48 V1](../use-cases/UC-48.md)); no task builds that step yet. |
| Vote option | The option of an individual vote is the individual's identifier, as a value's identifier is the option of a list field, so the final values of an individual field are individuals. `get_field_standing` turns an option back into an answer: «not identifiable» for an expert's unknown, a proposal for an individual that is still Proposed, and an individual of the catalogue for any other. |
| Species field | A proposal needs the species field Final on a species identified individually ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026)). An answer for a catalogue individual or «not identifiable» is saved whatever the species field says. |
| Vote while the species is open | The rule gives an individual answer no vote while the animal's species field is not Final ([UC-48 E9](../use-cases/UC-48.md), [D-286](../decisions.md#phase-2-requirements-september-to-november-2026)). The judge reads that field's state as the last judgement left it, which is its state at the arrival being handled. |
| Two tracks | Only her own current answers keep an individual off a second track, and two codes that a standing merge joins count as one individual ([UC-48 E4](../use-cases/UC-48.md), [D-274](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Her views | A view that she picks or marks must be a medium of the animal's sequence, and an answer whose parts do not fit its kind is an invalid input. |
| The flank of a view | Each view that she picks needs its flank, because the picked views become reference photos and a reference photo always has a flank ([UC-48](../use-cases/UC-48.md) V1.2). She may also mark a view that she does not pick, and an answer that marks one view with two flanks is an invalid input. |
| Answers without flanks | The body of the `Answer` record carries the key `view_flanks` only when she marked a view. An answer written before the key existed therefore reads as one that marks none ([D-1093](../decisions.md#design-points-fixed-before-the-code)). |
| Merge input | A merge of an individual with itself, or one that keeps a characteristic of neither individual, is an invalid input. An empty description keeps the description of the code kept. |
| What undo restores | The `Merge` record keeps the characteristics and description of both individuals before the merge, and its undoing restores them. A change of those two by another expert after the merge is replaced. |
| Rival version of the code kept | When a rival version of the code kept arrives before the merge's own, the merge still counts and the photos still move, since the merges place them, but the characteristics she named stay in the history. |
| Signatures of the merge: time | `Individual.merge_with`, `move_photos_to`, `restore_photos` and `restore_as_before` take the trusted time and the merge. `ReferencePhoto.move_to` takes the time, the act and the merge. |
| Signatures of the merge: individuals | `Merge.restore_individuals` takes both individuals and returns a `Restoration`, since a `Merge` holds only their identifiers. `Individual.refusal_with` reads `Individual.appearances`, the tracks that name it. |
| Signatures of the merge: photos | `Merge.restore_individuals` and `Individual.restore_photos` take `shown`, the photos that the merge moved and the catalogue still shows wherever they show now, since a later merge may have sent a photo on to another individual. |
| Signatures of the answer | `FieldOfASequence.add_answer` takes the time and an assignment that exists. `find_answer_on_other_track` takes the individual field of the track and returns her answer's identifier, since it reads one fact. |
| Proposed individual's creation | The sequence diagram creates the proposed individual through `add_individual` of the species (messages 10 to 11.1), which stays a skeleton. The command calls `Individual.create` directly, with the species that the animal's species field settled on. |
| The lock | An answer that she saves through a review or an escalation assignment locks as she saves it, and `get_answer_lock` reads the lock ([UC-48 V6](../use-cases/UC-48.md), [D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). `record_individual_answer` does not check the lock yet, so it accepts her second answer on the field, while UC-48 V6 keeps her first one. |
| Judging again | A record that touches a species field judges the fields that depend on it too, the individual among them ([D-865](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Another species | Once the species field is Final on another species, or an expert corrected it, an answer that names an individual of the old species stops voting ([D-286](../decisions.md#phase-2-requirements-september-to-november-2026), [D-865](../decisions.md#phase-2-requirements-september-to-november-2026)). The row keeps its verdict, so the answer counts again if the animal returns to that species. |
| Left to other tasks: counted answers | Answers that wait for a species that is merely Open stay `counted = 1`, so they still count for a deletion and a merge, although [UC-48 E9](../use-cases/UC-48.md) says they stop. |
| Left to other tasks: ended tracks | An answer on a track that a join or a give ended still keeps an individual from deletion, although nobody is asked that field ([UC-02 V7.4](../use-cases/UC-02.md)). |
| Left to other tasks: the individual's expert | The rule does not read `individual_needs_expert` yet, so annotators alone can make an individual Final. By default the individual field needs one expert among those who agree ([D-286](../decisions.md#phase-2-requirements-september-to-november-2026), [UC-48](../use-cases/UC-48.md)). |

## How the catalogue of individuals reads

Eleven queries serve the catalogue screens of [UC-49](../use-cases/UC-49.md). Each reads Annotation's own file and, through their views, Media, the Field register and the people of Synchronisation and membership, and writes nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The pure rules live in `annotation/catalogue_rules.py` and the SQL in `annotation/catalogue_reads.py`, except that of sightings and pending sequences, which `annotation/individual_reads.py` holds. The following table gives what each query does:

| Query | What it does |
|---|---|
| `list_individuals` | Lists the confirmed individuals of a species that carry every characteristic picked, in the order of their codes. Each comes with its best photo and its count of sightings. |
| `list_characteristics` | Lists the characteristics kept for a species identified individually ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_individual`, `get_individual_by_code` | Give one individual with its photos. A code that a standing merge absorbed leads to the individual that keeps it ([UC-49 V1](../use-cases/UC-49.md)). |
| `get_individual_detail` | Adds the sightings, the number of sequences whose answers still wait, and the flanks that the reader has no photo to open. A sighting shows the station's code and height band, never coordinates, a locality or a habitat ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_individual_use` | Counts the sightings and the counting answers that keep an individual from deletion ([UC-49 E2](../use-cases/UC-49.md)). |
| `get_individual_removal` | Gives the code of a deleted individual and whether a species correction took its sightings ([UC-49 main-delete](../use-cases/UC-49.md)). |
| `get_code_proposal` | Says who holds a taken code and proposes the next one ([UC-49 E1](../use-cases/UC-49.md)). |
| `list_merges`, `list_merged_individuals` | List the merges in force of an individual with who made each, and the two individuals of an undone merge ([UC-49 V5](../use-cases/UC-49.md)). |
| `get_merge_refusal` | Gives why a merge is refused by the rule that `merge_individuals` applies ([D-450](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Sightings | The consensus rule writes the individual of a Final individual field into the animal's track, and clears it once the field leaves Final. A removed track is no sighting and keeps no two individuals from a merge, and a sighting follows a standing merge to the individual kept ([D-1015](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Pending sequences | A sequence counts once while a counting answer on a track that still exists names the individual and its individual field is not Final ([D-286](../decisions.md#phase-2-requirements-september-to-november-2026)). An answer on an animal that left the species counts no more, while one that its author replaced still counts here and for a deletion ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Species corrected | A deleted individual carries the note when an answer that named it sits on an animal that left its species ([D-865](../decisions.md#phase-2-requirements-september-to-november-2026)). The animal left once it is Final on another value, or once an expert corrected the species, even while the field stays Open. |
| Next code | Codes with the same text before their last number form one series, and the proposal follows its greatest number with the same padding. A gap is never filled, and a code with no number starts its series at 2. |
| Photos and files | A flank lacks a photo when no file of it opens for the reader. Everyone opens an available file, and a coordinator also one in «Papelera» or marked «retener» ([D-1012](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| What a screen cannot show | A medium that shows any status is not on this computer, and only an erased file shows its reason ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Public file | A photo is public unless a standing not-public mark names its medium ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Station without altitude | `SightingView.height_band` is empty. The contract's type now allows that. |
| Who made a merge | `catalogue_version` keeps the author of each version, and `list_merges` shows the display name of the author of the merge ([D-580](../decisions.md#records-and-trust)). |
| After an undo | While the undoing waits to arrive, the reads of sightings and of pending sequences judge the affected fields again with it, and write nothing (`annotation/undone_merges.py`). Each individual therefore shows its own sightings, and a sighting that became Final on the code kept since the merge stays with it ([D-1015](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Waiver after an undo | The judgement of a waiting undoing reads the experts on hand as the subscriber does, so a field that is Final because no expert was active stays Final ([D-273](../decisions.md#phase-2-requirements-september-to-november-2026), [D-947](../decisions.md#phase-2-requirements-september-to-november-2026)). Each query judges the affected fields once, however many individuals it reads. |

The undoing of a merge also tells the authors of the answers on each reopened field and every coordinator ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). The Desktop shell's reaction `MergeUndoneNotice` sends that notice to the people whom `reopened_field` names.

The scenarios of [UC-49](../use-cases/UC-49.md) main, V1 to V5, E1 to E4 and E6 pass, in `tests/scenario_bindings/annotation/uc_49.py`. E5 and E7 wait for the tier that reads a given photo and refuses an unreadable one, which no task built. The second case of the main deletion arranges its corrected species by hand. A real correction to another species gives the same rows: the individual field leaves Final, and the track loses its individual. PACHA then no longer refuses the deletion ([D-865](../decisions.md#phase-2-requirements-september-to-november-2026)).

## How an expert reads the next animal, its candidates and the vote

Six queries serve the screen of [UC-48](../use-cases/UC-48.md): the next animal to identify, its candidate individuals, the outcome and the standing of her answer, the status of an individual and the other track that she named it on. Each reads Annotation's own file, and Media and the Field register through their views, and writes nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The pure rules live in `annotation/identifying.py` and the SQL in `annotation/identifying_reads.py`. The following table gives what each query does:

| Query | What it does |
|---|---|
| `get_next_animal_to_identify` | Offers the first animal of her review batches and escalations whose individual field waits for her, in the order of the doubtful fields, with its species Final on a species that the organisation tells apart. A field that she left open comes first and one that she set aside comes after the others ([UC-48 V5](../use-cases/UC-48.md)), and a sequence in repair offers no animal ([UC-48 E7](../use-cases/UC-48.md)). |
| `list_candidate_individuals` | Lists the confirmed individuals of the animal's species that carry every characteristic she picked. Those seen at the animal's station come first, then the most recently seen, and those never seen come last ([D-450](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_individual_outcome` | Gives her answer, the answers of the others with their authors and comments, and the standing. A person who has not answered gets none of them ([D-274](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_field_standing` | Gives the state, the points of each option, the lead, the lead the rule asks and what the field still needs, which is nothing once it is Final ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_individual_status` | Says whether an individual is Proposed, Confirmed, Merged or Deleted, and the individual that a standing merge kept. |
| `get_track_answered_with_individual` | Gives the other track of the sequence where her own current answer names the individual, or a code that a standing merge joins to it. Only her answers count ([D-274](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Views | The views are the media on which the animal has a box, read from Annotation's own boxes, since Media knows no tracks. Media gives only the camera's order and the state of each file ([D-1038](../decisions.md#technology-of-the-modules)). |
| Hidden boxes | A box that the detector's threshold hides from her makes no view, as the review screen shows no such box. When the threshold hides every box of the animal, all of them make views, because without a box the expert cannot tell which animal the field means. |
| Flank of a view | A view shows the flank from the latest counted answer on this animal that marks it, by the time its author wrote it ([D-371](../decisions.md#records-and-trust)). A discarded or superseded answer marks nothing, and a view that nobody marked shows no flank. |
| Blind | The flank comes alone, without the answer that marks it and without its author, because the vote stays hidden until she answers ([UC-48](../use-cases/UC-48.md) main.2). |
| Species of the animal | The species is the one that the animal's species field became Final on. An animal whose species field is Open, or is Final on a species that the organisation does not tell apart, is offered to nobody and has no candidate ([UC-48 E9](../use-cases/UC-48.md), [D-286](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Kind of an answer | The file keeps no kind of answer. An answer that names no individual is «not identifiable», one that names an individual still Proposed is a proposal that keeps its views, and any other is an individual of the catalogue. |
| Earlier answers | They are the others' current answers that no coordinator discarded, counted or not, in the order their authors wrote them ([D-521](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Her answer | Two answers that she saves before the first one arrives both stay Current. The outcome gives the one she wrote last ([D-371](../decisions.md#records-and-trust)). |
| Status of a merged individual | `merged_into` is the individual that the merge in force kept, not the end of a chain of merges. |
| Flanks in an outcome | In `get_individual_outcome`, her answer and the earlier answers of the others carry the flank of every view that their author marked, whatever the kind of the answer. An option of the vote joins the answers of several people, who may mark one view differently, so it carries no flank. |
| Both known-individual queries | `list_known_individuals` and `list_candidate_individuals` share one reading of the catalogue, so one rule orders both. |

The scenarios of [UC-48](../use-cases/UC-48.md) main, V4, V5, V6, E1, E4, E5, E7 and E8 pass, and the following table gives what each other flow waits for:

| Flows | What they wait for |
|---|---|
| V1, V2, V3 | Their step definitions, which no task wrote. |
| V7 | The task that binds the coordinators' list to the item `FieldNeedingAnotherExpert` of the Desktop shell's `get_pending_work`. |
| E3 | The clauses of `record_sequence_answers` on the individual of a track, which A-INDIVIDUAL-RULE (#1012) writes. Then a Desktop shell reaction that sends the notice of a reopened field, and the task that binds the coordinators' list. |
| E2, E9, E10 | A reaction of the Desktop shell that sends the notice of an answer that stops counting, or of a time limit that passed. E10 also waits for the list of late acts, which S-LATE-ACTS (#1011) builds. |

## How a coordinator shows the answers of a field on purpose

The commands `open_field_answers`, `open_sequence_answers` and `open_field_disagreements` of [UC-52](../use-cases/UC-52.md) and [UC-09](../use-cases/UC-09.md) V3 are built. Each writes one `ShownField` record for every field that the coordinator opens and has not opened before, and writes them all in one outbox call ([D-265](../decisions.md#records-and-trust)). A field she opens is what the review partition and the draw of the random checks will read to leave the field out of her work ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-782](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence she opens also closes her answers on it ([D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives what each command shows:

| Command | Fields it shows | Mark `closes_answers` |
|---|---|---|
| `open_field_answers` | The fields that she names. | False |
| `open_sequence_answers` | Every field of the sequence, except the fields of a track that a removal ended. | True |
| `open_field_disagreements` | The fields of one observation field, on the sequences of her scope, where people disagree. | False |

`ShownFieldHandler` derives the following rows. Each one comes out the same in any arrival order of the records, and after a record that arrives refused ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)):

| Row or column | Derived from | Rule |
|---|---|---|
| `shown_field` | Each `ShownField` record whose verdict is not NotCounted. | One row for each record: the field, the person (the record's author), the sequence, the time and the mark. A record that does not count takes its row back. |
| `field_of_a_sequence.shown_by` | The `shown_field` rows of the field. | The distinct people of the rows. The field's own record, when it arrives later, starts with the same set. |
| `answer.not_blind` | Each answer and the `shown_field` rows of its author on the field. | An answer given strictly after its author's `shown_at` is not blind, and an answer given before stays blind. Another person's answer is never marked. |
| `answer.locked` | Her answers, their `reply_opened_at`, the `shown_field` rows of the sequence and its fields not ended by a removal. | Every answer of hers on the sequence is locked once a row of hers has `closes_answers`, once she showed each of those fields, or once she opened the reply to her doubt on the sequence ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). A field that arrives later, or a removal that ends a track, changes which fields she still has to show. |
| `answer.locked`, review work | The kind of each answer's assignment. | An answer of review or escalation work stays locked whatever the shown fields say ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| The field that `create` takes | The sequence diagrams pass `field=self`, the field of a sequence, although the class diagram types the argument as an observation field. `ShownField.create` takes the field of a sequence. |
| The time | `FieldOfASequence.open_for` takes the trusted time, which the service reads once for the whole act, because a domain class reads no clock ([D-371](../decisions.md#records-and-trust)). |
| The person | The record's author is the coordinator, and the body names no person. A record therefore cannot show a field for another coordinator ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The sequence | The body names the field's sequence, so a computer closes her answers even before the field's own record arrives ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| The columns of `shown_field` | The class diagram gives the table only `shown_at`, so an addition gives it the field, the person, the sequence and `closes_answers`. |
| A sequence opened field by field | When she opened every field of the sequence one by one, her answers on it close at the last field, as the contract says they close once the shown fields exist. `open_sequence_answers` then finds `todo` empty and writes nothing. |
| A record that does not count | The handler takes back its row and her entry in `shown_by`, and sets the two marks of her answers again from the rows that remain, which include the reply that she opened ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). The task that writes the lock of an expert's answer ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)) adds that cause to the update. |
| The scope of a disagreement | The design reads the scope through `MediaView.get_scope_sequences`, whose body stays a skeleton, so `PartitionReads.sequences_in` reads it. A survey, a deployment, a batch or a person names a sequence, and the levels join as alternatives, except that a deleted deployment covers nothing ([D-390](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The period of a scope | The period keeps the days from its first to its last, both included, by the calendar of the deployment's place ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). A period with only one end leaves the other end open. |
| When people disagree | Two people disagree on a field when their current answers of annotation batches that arrived and count differ ([UC-09](../use-cases/UC-09.md)). An answer of unknown is no answer, and «not visible» is a position of its own. |
| Fields of several values | A field of several values disagrees when one value is chosen by some people and not by others, because each value votes on its own ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026)). Ana and Bea answer {Caminando, Olfateando} and Cal answers {Caminando}: they disagree. |
| The rank | At the genus, the genus of a species is the first word of its scientific name. At a family, an order or a class, two species agree when their rows share the taxonomic group of that rank. |
| A species without a group of the rank | A species whose group has another rank or none stands for itself at that rank, and so does one whose group row has not arrived, since the records of one act arrive in any order ([D-1091](../decisions.md#design-points-fixed-before-the-code)). The command refuses no rank, as its contract has no exception: the precondition P4 of `get_agreement_figures` holds that refusal ([UC-09](../use-cases/UC-09.md) E2), and its own task builds it. |
| One group for each species | The agreement figures read the finest group of a species alone, from `species.taxonomic_group`. Two felids whose rows keep their family therefore differ at the order, although `species_taxonomic_group` holds the group of each rank for the vote. |
| Who may show | The commands check no role, since their contracts name no exception. The arrival check judges the author's right, so the record of a person without the coordinator role does not count ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Who reads the shown fields | The review work, the places of a batch and the draw of an experts' check read the rows of `shown_field`, and the screens of UC-52 and UC-07 read `shown_by`. The coordinators' list «necesita otro experto o un especialista» does not name a shown field yet ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## How a partition proposes and reports its batches

The fourteen queries of UC-06 read Annotation's own file and, through `PartitionReads`, what Media and the Field register own ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). None changes state. The following table gives what each reads:

| Query | What it reads |
|---|---|
| `get_last_batch_size` | The size of the request that `accept_partition` last kept for the coordinator and kind on this computer. Before the first, 100 sequences for an annotation partition ([D-498](../decisions.md#phase-2-requirements-september-to-november-2026)) and 30 doubtful fields for a review partition (UC-06 V5.2). |
| `list_askable_fields` | Each open field, the sequences where it is Final, and its refusal: `FinalEverywhere`, or `Restricted` for a field kept to the coordinators, for one that they share with experts and specialists and for one that depends on either ([D-360](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)). It raises `NothingCanEnterBatch` when nothing of the scope can enter, and judges each waiting doubtful field of a review scope by the causes of the review cut. |
| `list_scope_locks`, `get_lock_conflict` | The locks of other coordinators that hold now, the earliest first, each with the levels of its scope that share a sequence with the request. |
| `get_batch_size_range` | 1 to the sequences of the scope, or to the doubtful fields that wait in it. A doubtful field with two reasons counts once ([UC-06 E4](../use-cases/UC-06.md), [D-508](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_partition_proposal`, `get_adjusted_proposal` | The scope, the facts of its sequences, the open batches that hold them and the rows of each asked field; the second only the facts of the proposal's sequences. A review request reads the review queue, the doubtful fields that open review batches hold and the species named on each track. |
| `list_left_out_groups`, `get_held_sequences` | The same classification of the scope, and the open annotation batches that hold sequences of it. For a review request, the open review batches that hold doubtful fields of the scope, and the sequences of those fields. |
| `get_partition_result`, `list_created_batches`, `list_waiting_sequences` | The batches that one acceptance made, their members, held fields and field rows. |
| `get_review_reminder`, `get_reopened_fields_reminder` | The doubtful fields that wait and that no open review batch holds, each counted once. The fields that a discarded answer left not Final on sequences that no open batch holds, except a field that waits for the experts. |

An annotation proposal classifies each sequence of the scope once, under the first cause that fits, in the following order ([UC-06 E1](../use-cases/UC-06.md)):

1. The period or a filter leaves it out.
2. An open annotation batch holds it.
3. One medium is unverified or unreadable.
4. Every medium is in «Papelera» or erased ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)).
5. A coordinator withdrew it.
6. Every field she asked is Final or waits in the review queue for the experts ([D-692](../decisions.md#phase-2-requirements-september-to-november-2026)).

A sequence that enters an annotation partition is cut by card, by station or at random, in the camera's order, so that the last batch of a group keeps the rest: 260 sequences at a size of 100 give batches of 100, 100 and 60. A released prioritised set is cut in rank order, and each batch takes the best rank among its sequences as its priority, recalculated after every merge, move or split. A field brings the fields it depends on, in turn, wherever they are not Final ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026)). A medium with no usable time counts as neither day nor night ([D-981](../decisions.md#phase-2-requirements-september-to-november-2026)).

A restricted field is either kept to the coordinators or shared by them with experts and specialists. An annotation request asks no field that experts may see, and a field kept to the coordinators goes alone into a batch of its own ([D-1021](../decisions.md#phase-2-requirements-september-to-november-2026)). A request also refuses a field that depends, directly or in turn, on a restricted field of either kind, and `list_askable_fields` gives that field `Restricted`, because its answer could tell what the restricted field hides ([UC-43 E12](../use-cases/UC-43.md), [QA-0](../quality-attributes.md#qa-0-and-the-two-folders); [D-1114](../decisions.md#how-the-coding-runs)). A field kept to the coordinators that goes alone still brings the fields it depends on wherever they are not Final, restricted or not, since only coordinators take that batch.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Facts of a sequence | `PartitionReads.facts_of` gives card, station, camera, time, media, withdrawal and confidence, and `model_untested` gives the mark that the current model of an asked field carries ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). The first medium gives the card and the deployment, and the rank comes from the released set, which Annotation reads from its own file. |
| Survey of a sequence | A sequence takes the survey whose period holds its capture day at the deployment's place, as A109 derives a batch's survey ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). S26 runs from 1 January to 30 June 2030 and S27 from 1 July 2030, so a sequence of 7 August 2030 shows S27 and its batch code starts «S27-» ([D-348](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Survey when several or none hold the day | Among several surveys whose periods hold the day, a live one comes first, then the earlier first day, then the identifier. When no period holds the day, the first survey in that order stands in. |
| Batch of no survey | A coordinator may leave a deployment out of every survey ([D-611](../decisions.md#phase-2-requirements-september-to-november-2026), [D-785](../decisions.md#phase-2-requirements-september-to-november-2026)), yet a proposed batch names a survey and its code starts with the survey's code. No decision says what such a batch names, so a proposal over its sequences answers 501 until the planner decides ([D-1114](../decisions.md#how-the-coding-runs)). |
| Last batch size | `accept_partition` takes `batch_size`, the size of the request whose proposal she accepts, refuses a size under 1, and keeps it in `LocalWorkStore` for the coordinator and the partition's kind, so `get_last_batch_size` offers the size she used last ([D-498](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs)). A request of 100 over a deployment of 60 sequences offers 100 next, and a merge of two batches of 60 into one of 120 still offers 100. |
| First size of a review partition | UC-06 V5.2 gives 30 doubtful fields, and the contract's goal text gives 100 for every kind. The use case governs, because its scenarios are the acceptance tests ([D-1047](../decisions.md#rules-of-the-code), [D-1114](../decisions.md#how-the-coding-runs)); an annotation partition starts at 100 sequences. |
| Progress of a batch | A membership ends when its sequence becomes complete, so a batch's share complete and its progress count the sequences it holds and those it freed as complete, and leave out those a coordinator moved out. Its period and cameras cover the same sequences. |
| Priority of a batch | The priority is the best rank among the sequences that a batch holds now ([D-533](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence that becomes complete leaves the batch, so the priority falls as its best sequences are done, and a complete batch shows none. |
| Key of an offcut | A split names its offcut «b0-split», then «b0-split-2» and so on, so that no two batches of a proposal share a key. |
| Entity methods the diagrams name | A query that joins several of Annotation's tables, or another module's views, computes its result in the service, the query side of CQRS ([D-1050](../decisions.md#technology-of-the-modules), [D-1114](../decisions.md#how-the-coding-runs)). The skeletons `Batch.summarise`, `AnnotationBatch.summarise`, `Batch.waiting_sequences` and `ObservationField.summarise_askable` are deleted, so `_summarise_batch` is the one home of a batch's summary; `PartitionLock.summarise_conflict`, with `shared_levels`, and `PartitionLock.levels` stay on the lock, since they read only its row and what the service passes. |
| Batches of a lock | The `batch` table has a column `partition_lock`, which the subscriber fills from the batch record's body, since the record of both kinds of batch names its lock ([D-1114](../decisions.md#how-the-coding-runs)). `list_created_batches` and `get_partition_result` read it, so two acceptances in one millisecond list only their own batches. |
| Reading a lock's batches | `get_partition_result` takes the batches of its lock from `_find_batches_made_under`, as `list_created_batches` does, in place of `_find_act_result`. For a deleted batch, `get_batch_change_result` reads the batches that a split or a merge made, by the rule of «Batches a split made», since a change has no lock. |
| Fields of a lock | A lock records its level and no field, so `asked_fields` is empty and the screen says «with every field» ([UC-06 E3](../use-cases/UC-06.md)). |
| Confidence bands | Sure from 0.80, unsure from 0.50, very unsure below, and «without a proposal» for a sequence with no confidence ([D-500](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Day or night of a sequence | Night when at least half of its timed media are night media. |
| Difficulty | The mean of the night share and the share of very unsure sequences, with the reasons that reach half. A summary shows the middle of the class's third ([D-328](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Warning of a move | A move that makes two batches' days cross returns the proposal unchanged until the coordinator repeats it with `warning_confirmed`, since the result has no field for a warning. A review batch follows no camera order, so a move between review batches warns of nothing. |
| Batch size | A size above the scope gives one batch, and `get_batch_size_range` gives the window the range for its alert ([D-508](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Not built yet | The filters for species, type of observation, species basis and field state raise `NotImplementedError` with the task they wait for. |
| Reopened fields | The module keeps no reason for a reopening, so the reminder names a discard and counts the fields that a discarded answer left not Final. The contract returns the reminder as soon as one field waits, while UC-06 V11.1 gives it the default of V5 (more than 50 fields, or one waiting more than 3 days), so the planner decides which holds ([D-1114](../decisions.md#how-the-coding-runs)). |
| Reopened fields that wait for experts | The reminder leaves out a reopened field that waits in the review queue, since the review reminder counts it ([UC-06 V11.1](../use-cases/UC-06.md), [D-986](../decisions.md#phase-2-requirements-september-to-november-2026)). A sensitive species that one expert agreed on counts in both reminders while annotators may still answer it ([D-741](../decisions.md#consensus-and-review)). |
| Which sequences and fields reopened | The reminder's contract names no sequence and no field, while [UC-06 V11.2](../use-cases/UC-06.md) starts a partition narrowed to the reopened sequences that asks their fields. The code adds `sequences` and `fields` to the reminder and `narrowed_to` to `PartitionRequest`, which only an annotation partition takes ([D-986](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1114](../decisions.md#how-the-coding-runs)). |
| Time to finish | `expected_minutes` is zero until the answers' task keeps the people's times. |

### How a review partition cuts the review queue

A review partition proposes review batches of doubtful fields, and `accept_partition` writes them (UC-06 V5). A doubtful field is one observation field of one sequence (C103). A doubtful field with no single species group enters a review batch that shows no group (A110). A review partition batches every waiting doubt at once ([D-343](../decisions.md#phase-2-requirements-september-to-november-2026)), and each group's batch goes to whoever knows the group, so such a doubtful field joins no group's batch. The design left the point open, and the decision of 22 December 2026 stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)).

The following table gives the rules of the cut:

| Point | What the cut does |
| --- | --- |
| Wait and reason | A doubtful field counts once, however many reasons put it in the review queue, and has waited since its earliest entry. It shows the reason that entered last among those the coordinator asked for. |
| Left out | A doubtful field counts once, under the first cause: the request's period, reasons or fields; an open review batch that holds it ([D-517](../decisions.md#phase-2-requirements-september-to-november-2026)); its media or a withdrawal; a row on the coordinators' list ([D-914](../decisions.md#phase-2-requirements-september-to-november-2026), [D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). An annotation batch holds no doubtful field back ([D-516](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Species | Each queue row reads the species of its track, or every species row of the sequence when the queue row names no track or its track has no species row (A83). A Final species row gives its values and any other row those of its counted answers, so unknown, «no se ve», blank and unaccepted model proposals name no species ([D-938](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Group | A doubtful field takes the group that holds every species named. It takes none when nobody named a species, a species stands in no group or the species stand in two groups. |
| Parts | The cut separates surveys, each field kept to the coordinators ([D-1021](../decisions.md#phase-2-requirements-september-to-november-2026)) and, by species group, the groups. The proposal lists the groups by name, then the batches with no group, then the fields kept to the coordinators. |
| Order and size | In a part, the sequence that has waited longest comes first, and a batch closes when the next sequence would pass the size. Only a sequence with more doubtful fields than the size is split. |
| Request | A review partition is cut by species group or survey, and takes a period, reasons and fields ([D-507](../decisions.md#phase-2-requirements-september-to-november-2026)). A filter of the sequences, a blind request or another criterion raises `InvalidInputError`, and a scope with no waiting doubtful field gives `ScopeHoldsNone`. |
| Adjusting | A split, a merge or a move keeps each doubtful field once and lists each sequence once in a batch. The new batch shows a group only while every batch that gave it doubtful fields shows that group. |
| Acceptance | `accept_partition` refuses a doubtful field that an open review batch holds or that two proposed batches name. It still takes one on the coordinators' list ([UC-19 V4](../use-cases/UC-19.md)). |

As a worked example, a coordinator asks for review batches of a survey by species group, up to 30 doubtful fields each. Of 59 waiting doubtful fields, 2 are flags of the only expert, so they stand on the coordinators' list and stay out. The other 57 give three batches: 24 doubtful fields on birds, 21 on large mammals and 12 on small mammals. A request narrowed to the reason «Especie sensible» instead gives one batch of 10 and leaves out 49. At the same size, 45 doubtful fields of one group on 45 sequences give batches of 30 and 15.

## How the annotation screen reads an assignment

Ten queries of UC-02 read Annotation's own file, and the pure rules live in `annotation/answering.py`. The code decides the following points, which the design leaves open:

| Point | What the code does |
| --- | --- |
| Order of the sequences left | The sequences [left open](#how-pacha-keeps-the-answer-that-she-has-not-saved) come first, and then the others from the model's least sure one to those without a confidence. The sequences set aside follow in the order she left them, and those that came back from repair come last in the order they came back. |
| Already prepared | «Already prepared» has no reading yet, so every held sequence counts. |
| Sequence left | A held sequence that she has not answered is left until every asked field is Final, and one that she answered is left only while she [left it open](#how-pacha-keeps-the-answer-that-she-has-not-saved) with unsaved work. A discarded answer counts as none ([D-521](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Counts at the end | Answered, flagged and blank count each sequence once: a flag wins over a blank, a blank over a plain answer, so 37, 2 and 1 add up to 40. |
| Consistency rules | A missing asked field is an Error on its track, and a count above the tracks she answers as its species is a Warning: a deer count of 2 beside two tapir tracks warns. The rule «an individual without a species» has no check yet, so a count on a track without a species warns of nothing. |
| Comment readers | Coordinators, experts and specialists read a comment, never another annotator; a field kept to the coordinators narrows it to them ([D-955](../decisions.md#privacy-and-storage)). |
| Notice | An open assignment that nothing changed has no notice, and the query answers 422. A Complete assignment reads as `Completed`, unless a freeing completed it, and then the notice tells that freeing with its reason ([UC-02](../use-cases/UC-02.md) E10). |
| Changes of her batch | Only a freeing or a restriction that arrived after her assignment was issued counts, and the notice tells the later of the two. A freeing that completed her take at the take's arrival counts too, since her computer had not read it, and `annotation/notice_changes.py` compares these stamps ([D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Notice of a restricted field | `FieldRestricted` tells that a field of the batch's record was hers to answer at the issue of her assignment and is not now, even when she has nothing left to answer ([UC-02](../use-cases/UC-02.md) E15, [D-955](../decisions.md#privacy-and-storage)). A field restricted before the issue is none that she lost. |
| Values of a restricted field | `get_next_sequence` and `list_tracks` show no value, behaviour span or individual of a field restricted from her roles ([UC-02](../use-cases/UC-02.md) E15.1, [D-955](../decisions.md#privacy-and-storage)). Her saved answers stay in the file, and `get_current_answer` still returns them, a point that a later task may change ([D-1114](../decisions.md#how-the-coding-runs)). |
| Photos still to come | `get_next_sequence` gives the first sequence left whose photos are on this computer, and else the first one left, whose missing photos the screen shows ([UC-02](../use-cases/UC-02.md) E3, E11). A lost, erased or binned file holds no sequence back in `MediaReads.holds_here`, since no computer brings it any more ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A retained photo | A file marked «retener» stays on the coordinators' computers, yet `holds_here` waits for it on every computer ([UC-10](../use-cases/UC-10.md) V7.2, [D-956](../decisions.md#phase-2-requirements-september-to-november-2026)). An annotator therefore gets its sequence after those whose photos are here, a point open until the read can tell whose computer it serves ([D-1114](../decisions.md#how-the-coding-runs)). |
| Height band | `get_next_sequence` reads the 500 m band of the station's altitude through the Field register's `DeploymentView.height_band_of`, never the altitude itself ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). A station without an altitude has no band, so the screen shows its code, date and time alone, a point open to reopening ([D-1114](../decisions.md#how-the-coding-runs)). |
| Raised count | `get_current_answer` gives a raised count for each species whose count answer exceeds the tracks she answered as that species. The query reads the fields that fill the Camtrap DP columns `scientificName` and `count`, so a count of 7 over 3 tracks of one species reads back as 7. |
| Fields of a track | `place_box` gives a new track «Tipo de observación» alone, and her first answer to any other field creates that field of the sequence ([D-1114](../decisions.md#how-the-coding-runs)). Example: she draws Animal 2 and answers its species, count and behaviour, so `record_sequence_answers` writes three `FieldOfASequence` records before her answers. |
| Space freed | `MediaView.local_size` sums the recorded sizes of the batch's media that Media's local store keeps, each at the path its import recorded, and `get_space_freed` answers with that sum. An absolute path, or one that climbs out with «..», names no file there. |

`get_comment_preview` reads the sequence's fields from Annotation's own file, so it needs no Media view ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The query `list_fields_to_answer` gives the annotation screen the fields of the annotator's assignment, each with its name, kind and choices ([UC-02](../use-cases/UC-02.md) main steps 1 to 3, V10 and E15). The screen reads every text from it for two reasons: `get_next_sequence` names each field and value by its identifier alone, and V10 shows the screen on a sequence that she answered earlier, which `get_next_sequence` never returns. The planner added the query to the catalog on 28 November 2026 as its 667th operation ([D-1114](../decisions.md#how-the-coding-runs)). The query reads Annotation's own file and the people view, and it follows the rules in the following table:

| Rule | What the query does |
| --- | --- |
| Which fields | The fields that `get_next_sequence` lists, picked by the same method, `_answerable_fields`. A field that a coordinator restricted from her roles stays out ([D-955](../decisions.md#privacy-and-storage)). |
| Their order | Each field follows the fields it depends on, among those she is asked, and a dependency outside them holds no field back ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026)). The other fields follow by name, compared without case and accents first, so «Águila» sorts beside «Aguila», and the name as written breaks a tie. |
| Their choices | The current values of a field, without the retired ones, in the order of `get_next_sequence`, which `_offered_values` gives both queries: values that a coordinator shows first, then the list's order, with the values she chose lately moved ahead. A species carries its scientific name and rank, and another value carries neither. |
| When she answered | `last_answered_at` is the time of her latest answer that names the value, the time that puts her recent choices first. |
| Number fields | A number field carries its unit and the range that the rule in force sets, the version that names the organisation as ruled; a field of another kind carries neither. When the rule sets no range, the field has none, as with the count of a new organisation, because the founding gives the count no range. |
| Texts | A name and a definition come as their author wrote them, with each translation beside them ([D-806](../decisions.md#phase-2-requirements-september-to-november-2026), [D-807](../decisions.md#phase-2-requirements-september-to-november-2026), [D-808](../decisions.md#phase-2-requirements-september-to-november-2026)). The file keeps each as a wording, which the founding subscriber writes ([D-1098](../decisions.md#design-points-fixed-before-the-code)). |

The pure function `fields_in_order` in `annotation/answering.py` holds the order, which the planner decided on 2 December 2026 and which stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)). A stored range without an upper limit raises `ValueError`, since the screen shows both limits. `get_next_sequence` keeps its result, so its choices still carry the definition as the column stores it, and the screen takes its texts from this query. The scenarios of UC-02 read the texts the same way: each step of main step 1 lists the fields beside the next sequence, and a step that checks a name or a definition reads that list.

The local API serves the query at its own address and admits annotators alone ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026), S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## How the screens read tracks, escalations and the answers on a field

Fifteen queries read an animal's tracks, the guide, the known individuals, an escalation and the answers on a field. The queries read Annotation's own file and, through their views, Media and the people of Synchronisation and membership, and write nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The pure rules live in `annotation/escalating.py` and `annotation/guide.py`, and the SQL in `annotation/escalation_reads.py`, `annotation/individual_reads.py` and `annotation/review_reads.py`. The code decides the following points, which the design leaves open:

| Point | What the code does |
| --- | --- |
| Boxes of a track | `list_tracks` shows the boxes of her own answers and the models' proposals, which a blind batch hides, and never another annotator's, while `get_next_sequence` shows every box of a track outside a blind batch. Both leave out what [Which boxes of the models a screen shows](#which-boxes-of-the-models-a-screen-shows) hides, and only `list_tracks` and a blind batch leave out a box that a removal ended. |
| Blind batch | `get_next_sequence` gives her own boxes and no proposal, and it and `list_tracks` leave out each track on which she has neither box nor answer ([UC-02 V17.1](../use-cases/UC-02.md), [D-796](../decisions.md#phase-2-requirements-september-to-november-2026)). Her unsaved work shows as she left it, its behaviour spans included, whether she set the sequence aside ([UC-02 V11.2](../use-cases/UC-02.md)) or left it open ([UC-02 E2.1](../use-cases/UC-02.md)). |
| Assignment of a sequence | Of her assignments on a sequence, an Issued or Being worked one comes first (she changes no answer of a Complete one, [UC-02 rules](../use-cases/UC-02.md#rules)), then one whose batch holds the sequence or else freed it as complete, and then the latest. `list_tracks` and the commands on boxes, tracks and proposals follow that assignment, so, while she works a blind batch, it stays blind beside a plain one that lost the sequence ([UC-06 V9.1](../use-cases/UC-06.md), [UC-02 V17.1](../use-cases/UC-02.md)). |
| Spans and individual of a track | `list_tracks` gives the behaviour spans of her current answers as offsets from the sequence's first moment, the earliest first. The query names by its code the individual of her current answer, unless that field is restricted from her, and gives no progress of the following, since nothing keeps that state. |
| Preview of an animal | `get_animal_preview` gives the boxes that the detector found and no box that a person placed or a model filled. A track that is no track of the sequence answers 404. |
| People in a sequence | `get_people_in_sequence` counts the person tracks and lists the media whose mark nobody lifted, as `get_people_and_vehicles` does for a review field. |
| Guide | `list_guide_parts` gives five parts, and four in a blind batch, which hides the proposals. Once she closed the guide on this computer, the query gives the parts only to a call from the help, with `from_help`, and records nothing (UC-02 V18.1, [D-1114](../decisions.md#how-the-coding-runs)). |
| Known individuals | The query lists the confirmed individuals of the species of her current answer, and only when the organisation tells that species apart. Those seen at the station of the sequence come first, then the most recently seen ([D-450](../decisions.md#phase-2-requirements-september-to-november-2026)), and a merged or deleted individual stays out. |
| Last sighting | The last sighting is the capture date of the latest sequence where a track names the individual. An individual with no sighting shows the earliest date and comes last. |
| Track that a give or a join ended | A track that a give or a join ended is no sighting (UC-02 V7.4). One statement reads the sightings of both queries, so the known individuals and the list of sightings agree. |
| Sightings of an individual | `list_individual_sightings` lists the media of each sequence whose track names the individual. A medium whose file Media never changed is available. |
| Place of an answer | A field with a waiting queue entry belongs in a review batch, a field that needs another expert with another expert or a specialist, and any other field in Annotate sequence ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Answers on a field | `list_answers_on_field` gives each current answer that no coordinator discarded, with its points under the rule in force now. The value stays the identifier of the value, as in `get_field_outcome`, and the rank is that of a species value. |
| Holding lost | The assignment that held the field decides the reason first: a cancelled batch, a cancelled, reassigned or handed back assignment. A Final field, an escalation that she issued and a discarded doubt follow in this order. |
| Holder now | The holder is the person of an open review batch that holds the field, or else the person an open escalation went to. The screen shows the holder's display name, and none when nobody holds the field. |
| Holder of two escalations | When open escalations went to two people, the one with the lowest identifier holds it, so every computer names the same person. |
| Who may receive | `list_refused_fields` gives the first reason that applies, in the order inactive, role missing, field not visible, already flagged, already answered. `list_escalation_candidates` lists a person once for each expert or specialist role in force when she may take every field. |
| History | `list_escalation_history` lists the escalations that named the field, the earliest first, with the words of the doubt that the sender wrote for this field. An erased doubt shows no words. |
| Fields leaving Final | `list_fields_leaving_final` replays the rule over the Final fields where the person has a counted answer in the role, without those answers ([D-914](../decisions.md#phase-2-requirements-september-to-november-2026)). A field that other answers keep Final stays out. |
| Sequences by level | The first level counts the sequences with a Final field, the second adds those with an expert answer, and the third every answer that no coordinator discarded. The level of models alone counts each sequence where a current model's label stands, by [the rules below](#which-labels-count-at-the-level-of-models-alone). |
| Scope of the levels | `list_sequence_counts_by_level` narrows by the survey, the deployments and the period of the filters. A filter on the cameras, the cards or the deployment groups narrows nothing until a Media view serves it. |
| Filter on the individual | A track names its individual, so that filter could narrow the scope now. The planner decides when ([D-1114](../decisions.md#how-the-coding-runs)). |
| Answer that holds a person | `get_answer_holding_person_or_vehicle` names the answer that stops the lift of a mark, with the value it chose or, for a box on a person's track, the kind of track. `lift_not_public_mark` refuses by the same read. |

The people view gains `active_holders`, which lists the active people who hold a role in force, once for each role, in the order of their display names. The local work store gains `guide_closed`, which reads the mark that `mark_guide_closed` keeps. `FieldStates.final_without` judges a field again without some answers and writes nothing.

UC-02 V5 and V13, UC-18 E1, UC-19 E1 to E4, E6 and E8, UC-36 V12 and the second example of UC-11 V5 pass. UC-19 E1 and UC-36 V12 run over one world: `tests/support/people_beside.py` keeps a computer of Synchronisation and membership beside Annotation's world, so `update_person` changes a person for real and the people view follows. UC-02 V18 runs to its last step, where the help shows the guide. AM-FLOWS (#1009) reads that step and makes the window ask the core for the parts.

The following flows wait, each for the reason that its binding under `tests/scenario_bindings/` gives:

| Flow | Waits for |
| --- | --- |
| UC-02 V1, V7, V14 | The filling model of Models and datasets. |
| UC-02 V8 | `export_package`. |
| UC-02 V15 | The clauses of `record_sequence_answers` on the individual of a track, which A-INDIVIDUAL-RULE (#1012) writes. |
| UC-11 V5, first example | The blank answer, which no operation records yet. |
| UC-21 E1 | `get_model_only_analysis`. |

## What an ML practitioner reads of a job's field (UC-28)

Two queries give the import of [UC-28](../use-cases/UC-28.md) its job, the observation field whose values the model proposes, and the values of that field. The import takes its job from `list_target_fields`, the fields that are not restricted, as the retraining of UC-34 does. That query's precondition «a model is Current» left its contract, because the first import happens while no model exists. The query `list_job_values` lists every value of the job's field, current and retired, so that a model's category mapped to a retired value still shows that value's name (UC-28 main step 1, E5.2 and V4.1). The following table gives the rules of its result:

| Part | What the query gives |
| --- | --- |
| Name | The name as its author wrote it, with each translation beside it ([D-806](../decisions.md#phase-2-requirements-september-to-november-2026), [D-807](../decisions.md#phase-2-requirements-september-to-november-2026), [D-808](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Species | The scientific name and rank of a species; another value carries neither. |
| Status | Current or Retired, so the mapping dialog offers only the current values. |
| Order | By name, compared without case and accents first, as `list_fields_to_answer` orders its fields. The name with its accents and then the identifier break a tie. |
| Restricted field | A field whose readers do not admit the ML practitioner gives no value ([D-955](../decisions.md#privacy-and-storage)). |

The query exists because a mapping line holds a value's identifier alone, and `get_observation_field` admits only experts and coordinators. The planner decided both changes on 3 December 2026, and each stays reopenable ([D-1114](../decisions.md#how-the-coding-runs)). The role matrix admits ML practitioners alone to `list_job_values` ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)), and the local API serves it at its own address (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The task that binds the query to the scenarios of UC-28 is still to come, so none of them calls it yet.

The following table gives how the body works:

| Point | What the code does |
| --- | --- |
| Reading | `FieldReads.find` gives the field with its values, retired ones included and a value whose deletion waits to be sent left out. `FieldReads.taxa_of` gives the taxon of each species, and `job_values` of `annotation/job_values.py` builds the list. |
| Order | `name_order` of `annotation/answering.py` gives the key, and `list_fields_to_answer` uses it too. Its last part is the identifier, so two values of one name keep one order on every computer. |
| Who reads | Step 3 of the contract calls `PeopleView.may_read`, whose body is still to come and which Annotation's port `PeopleReads` does not offer, so the query applies `may_answer` to her roles ([D-955](../decisions.md#privacy-and-storage)). A practitioner who also holds an admitted role, such as coordinator, reads a restricted field, and the query can call `may_read` once the view has its body. |
| Unknown field | A field that Annotation's file does not hold raises `UnknownIdentifierError`, which the local API answers with 404. |
| Unknown person | Before the query runs, the role matrix refuses a person whom the people view does not hold with 403 `ActOutsideRole`, since she holds no role. Called directly, the query raises `UnknownIdentifierError` for her. |

## How the observation fields keep their versions

The commands `create_observation_field`, `update_observation_field`, `add_field_values`, `mark_values_shown_first`, `delete_observation_field`, `delete_field_value`, `merge_values`, `split_value`, `restrict_observation_field`, `change_field_readers` and `lift_field_restriction` of [UC-43](../use-cases/UC-43.md) are built. A field, a value and a number field's setting are each their own record, and a later change makes a new record that supersedes the version it replaces, so the history keeps every earlier name ([D-265](../decisions.md#records-and-trust), [D-580](../decisions.md#records-and-trust)). The following table gives the records of one act and the rows that the handlers derive from them:

| Record of the act | Written when | Rows derived |
|---|---|---|
| `ObservationField`, version 1, whose identifier is the field's | Always; the body holds the whole field, readers included | `observation_field`, `observation_field_dependents`, and `number_field` for a number |
| `NumberFieldSetting` | The kind is number; it names the rule version in force, the range and the tolerance | `number_field_setting`, from the first setting that the author of the field's first version signed, unless a version of the rule that arrived earlier gives the field one |
| `FieldValue`, version 1, one per row with a name | The draft holds values; each takes the next place in the list | `field_value` |
| `FieldValue`, a later version | An update adds a value to a list field, or renames, defines or retires one | `field_value`, from the version in force |
| `Species`, version 1, one per row with a name | An update or a table adds a value to the species field; the body holds the scientific name, the rank, the feeding guild, the finest group and the group of each rank | `field_value`, `species` and `species_taxonomic_group` |
| `TaxonomicGroup`, one per class, order or family that the list lacks | A table gives the species field a group that the organisation's list does not hold ([D-768](../decisions.md#phase-2-requirements-september-to-november-2026)) | `taxonomic_group` |
| `ThreatCategoryProposal`, one per category that a row gives | A row of a species table names a category on the IUCN list or the national list | `threat_category_proposal`, pending |
| `FieldValue`, a later version that sets or clears «shown first» | `mark_values_shown_first` changes the mark of a value, a species included | `field_value` |
| `ObservationField`, a later version | An update renames or describes the field, changes its dependencies or retires it | The field's rows, and for a retirement the open batches (see below) |
| `ObservationField`, a deletion | `delete_observation_field`; the body names the field in `removed` and holds no name | No row, once the deletion arrives and counts: the field, its values and its links go, and so does its place in the open batches |
| `FieldValue`, a deletion | `delete_field_value`; the body names the value in `removed` and its field | No row of the value, once the deletion arrives and counts |
| `FieldValue`, a later version that retires | `merge_values` and `split_value`, beside the new values; the body keeps `replaced_by`, the values that replace it | `field_value`, and `field_value_replacing_values` for each replacing value that shows |
| `SpeciesConsensusSetting`, one per new species | A merge or a split of the species field; it names the rule version in force, the species, its two threat categories and the sensitive mark | None; each computer works out the row of `species_consensus_setting`, as «Who gives a new species its setting» says |
| `ObservationField`, a later version that gives other readers | `restrict_observation_field`, `change_field_readers` and `lift_field_restriction`; the body holds the whole field with its new `readers` | The field's rows, and the open batches (see below) |
| `FieldConsensusSetting` | `restrict_observation_field`; it names the rule version in force, the field, the agreeing answers and the version that restricts | `field_consensus_setting`, while that version counts and the field is restricted |
| `Answer`, a version that blanks | `restrict_observation_field` when she blanks; the body holds `blanked`, the answer and its field, and no value or comment | `answer_blanking`, and `answer.blanked` |

The handlers of `pacha.annotation.field_records` keep each version and its author in `field_version`, then rebuild the shown rows from what they keep. `pacha.annotation.field_reads` reads a field back with its values, its dependencies, its dependents, its answers and its version in force. The following table gives the rules that arrival applies ([D-370](../decisions.md#records-and-trust)):

| Rule | What the code does |
|---|---|
| Name held first | A creation counts only when no other field holds one of its names in any language, whatever the capitals ([UC-43 E1](../use-cases/UC-43.md), [I-72](../domain-model/annotation.md#rules)). The holders are the fields that PACHA gave and the fields whose creation arrived and counts, each under the name that its arrived versions leave. |
| Value named first | A value's creation counts only when no other value of the field that arrived and counts holds one of its names, in any language and whatever the capitals, and, for a species, no other species holds its scientific name ([UC-43 E1.1](../use-cases/UC-43.md), [I-72](../domain-model/annotation.md#rules)). A value that PACHA gave holds its given name until a change of it arrives. |
| Names a deletion frees | A value whose deletion arrived and counts holds neither its name nor, for a species, its scientific name, so a creation that arrives after it takes them ([UC-43 Delete](../use-cases/UC-43.md)). A deletion that only waits frees nothing for an arrival, yet its author's computer already frees the name for her own creation that waits (row «Names her own waiting act frees»). |
| Names her own waiting act frees | A creation that waits is judged with the deletions and renames that its author still has waiting, from an earlier act or from the same change: a deleted value holds no name, and a renamed one holds its new name. Her value shows at once under a freed name, and it counts at its arrival when that deletion or rename counts and no rival took the name first, whatever the order of the file's records ([D-577](../decisions.md#records-and-trust), [D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| Proposal and group | A proposal shows once its species shows, so a species that lost its name, or that a deletion took, leaves no proposal. A group counts when its record does, even when the species that the same table added lost their names. |
| Rename that waits | A rename that still waits on one computer holds no name against a rival, because the other computers have not seen it. A field that PACHA gave keeps its given name for this judgement until a change of it arrives ([D-1098](../decisions.md#design-points-fixed-before-the-code)). |
| Name of what replaces a value | A value holds no name, and no scientific name, against the value that replaces it, so a merge may keep one of the names it joins ([UC-43 V3](../use-cases/UC-43.md), [I-72](../domain-model/annotation.md#rules)). The retirement that names the new value frees its names for the creations of its file, whichever record came first. |
| Who signs the readers | A version that gives other readers than the version it replaces counts only when its author held the coordinator role at its arrival, which the people view tells ([UC-43 V5 and V7](../use-cases/UC-43.md), [D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). A version that fails keeps no row, as a record that the arrival check refuses, so it blocks no rival. |
| A version that arrives before the one that it replaces | Annotation holds no readers to compare it with, so the arrival check alone compares those of the two versions ([UC-10 E11](../use-cases/UC-10.md)). |
| The setting that shows | A `FieldConsensusSetting` shows while the version that restricts counts and the field is restricted, so a restriction that lost to a rival, and a lifting, leave no setting. Of two settings, the one whose restricting version came last shows. |
| A blanking | An answer is blanked while one blanking of it counts or waits ([D-953](../decisions.md#records-and-trust)). A blanking counts when its author held the coordinator role at its arrival, a refusal at arrival is final, and a blanking that arrives before its answer marks the answer once the answer arrives. |
| Waiting creation | The author's waiting creation hides once a rival arrives, and stays in `field_version` with `counts = 0`. The notice of [UC-43 E1.1](../use-cases/UC-43.md) is not built yet, and it will read that row. |
| One individual field | The same rule gives the one place of the individual field to the creation that arrived first ([I-50](../domain-model/annotation.md#rules)). |
| Any order | Each handler rebuilds the field's rows from every version the file keeps, so a value that arrives before its field shows once the field arrives. A field whose creation does not count shows no value and no setting. |
| Refused act | A record that fails the arrival check, such as one signed by a person without the expert or coordinator role, leaves no row ([D-801](../decisions.md#phase-2-requirements-september-to-november-2026), CE-6). |
| Change overtaken | Of two changes that replace the same version of a field or of a value, the one whose record arrived first counts, and the other stays in `field_version` with `counts = 0` ([UC-43 E10](../use-cases/UC-43.md)). A version that replaces a version that does not count is not counted either, since she makes both changes again. |
| A second creation of a field | No command creates a field twice, so only a forged record does. The creation whose record arrived first counts, and the second one stays in `field_version` with `counts = 0`, as does each version that replaces it ([UC-43 E10](../use-cases/UC-43.md)). |
| Notice to the loser | The notice to the author of the change that lost is not built yet ([UC-43 E10.1](../use-cases/UC-43.md)). `get_observation_field` cannot tell her, since its view has no place for a change that lost. |
| Retirement leaves the batches | When a retirement or a deletion of a field arrives and counts, its rows leave `annotation_batch_asked_fields` for every open batch that asked it, and those batches judge their sequences again (see «How open batches follow their fields»). A batch that is cancelled or deleted keeps the field its answers were given to. |
| Batch after the retirement | A batch that arrives or waits after a retirement or a deletion arrived asks no such field, since its rows follow from its record and from the versions that arrived. A retirement or a deletion that still waits changes no batch. |
| Deletion beaten by an answer | A deletion counts unless an answer that arrived before it, and still counts, names the field or the value. When one does, the deletion stays in `field_version` with `counts = 0` and shows nothing, and her computer shows the field or the value again ([UC-43 E3.1](../use-cases/UC-43.md), [D-370](../decisions.md#records-and-trust)). |
| Notice to the loser of a deletion | The notice that tells the author is not built yet ([UC-43 E3.1](../use-cases/UC-43.md)). The row with `counts = 0` keeps what that notice will read. |
| Answers that do not beat it | An answer that waits in an outbox, an answer that the arrival check did not count and a model's proposal do not beat a deletion. An answer to another value of the field does not beat the deletion of a value. |
| Judged once | Each arrival is judged once, from the records that arrived before it, and a record that still waits is judged only when it arrives, so a replay in arrival order rebuilds the same rows (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#design-points-fixed-before-the-code)). |

For example, a coordinator and an expert save «Altura de la vegetación» on two computers before either sees the other's act. The expert's file reaches the cloud first. Every computer then shows the expert's field with its values, and the coordinator's field stays in the history, not counted.

`create_observation_field` refuses a name that another field holds in one of its languages (exception X1), names the field that holds it, and refuses a second individual field (X2) before it writes. It also refuses a draft whose two values share a name ([I-72](../domain-model/annotation.md#rules)).

`update_observation_field` reads the field in the version in force, applies the change in memory through `pacha.annotation.field_changes`, and refuses before it writes. The following table gives the refusals in the order of the sequence diagram, each with its boundary:

| Exception | Refused when | Boundary the tests check |
|---|---|---|
| `NameAlreadyHeld` (X1) | A new field name, a new or renamed value name, or a new scientific name clashes with a held one in any language and whatever the capitals, retired ones included. The message names the field, value or species that holds it. | A field may take its own name in other capitals. A value may take the name that another value leaves in the same change. |
| `DependencyCircle` (X2) | The chosen dependencies lead back to the field; the message names the circle from the field back to itself ([I-14](../domain-model/annotation.md#rules)). | A diamond closes no circle. |
| `FieldHasCurrentDependents` (X3) | The change retires the field and a field that is not retired depends on it. | The retirement passes once the dependents are retired. |
| `FieldChangedMeanwhile` (X4) | The field's version in force is not the one that the person read last. | A value that someone else saved moves no field version. |

A change writes its records in the order that the diagram appends them: the added values, the changed values and the field. A value's version never moves the field's, so the field gets a record only when its name, description, dependencies or retirement change. A change that leaves every part as it is writes no act.

For example, an expert renames the value «Camina» of «Qué hace» while a coordinator retires it on another computer. Both changes replace the same version. The record that reaches the cloud first counts on every computer, and the other stays in the history, not counted.

`add_field_values` reads the table through `pacha.annotation.value_tables`, refuses before it writes, and adds every row that no rule refuses. A refused row stops no other row ([UC-43 E1.2](../use-cases/UC-43.md)). The following table gives each refusal and the boundary that the tests check:

| Refusal | When | Boundary the tests check |
|---|---|---|
| `InvalidInputError` | The field is fixed, or it is neither a list field nor the species field (P3 and P4). | «Tipo de observación» is a fixed list, and «Cuántos» a fixed number. |
| `ValueTableLacksColumn` (X1) | No heading names the value's name or, for the species field, its scientific name ([UC-43 E7](../use-cases/UC-43.md)). Nothing is written. | A mistyped heading adds nothing, and the right heading adds every row. |
| Row with no name, or with no scientific name | The row gives no name, or a row of the species field gives no scientific name. | A blank line of the file is no row, and the import names these rows apart from the names in use. |
| Row whose name is held | Another value of the field, an earlier row of the table or another field of the organisation holds one of its names ([I-72](../domain-model/annotation.md#rules)). | A name in the other language or in other capitals is held. A field may hold its own name. |
| Row whose scientific name is held | Another species or an earlier row holds the scientific name, whatever its capitals and spaces. | The second of two equal rows is refused, and the first is added. |

The command writes its records in the order of the diagram: the groups, the values and the proposals. Only a table of the species field writes groups, so a family column in a list table writes none. A table whose every row is refused writes no act. The service keeps the added values, the names refused as already in use, the incomplete rows and the proposals of the last table for each person and field, in memory. `get_value_import_result` reads them ([UC-43 V2.2](../use-cases/UC-43.md)). A restart of the core between the command and the screen's read loses them, and the query then breaks its P3.

For example, a coordinator gives «Especie» a table of 44 species, and the field holds «Oso andino» and «Puma» already. The command adds the 42 other species and names the two that it refused. It also writes a group for each class, order and family that the list lacked, and a pending proposal for each category that the table gave. The list of sensitive species stays as it was until a coordinator accepts a category in UC-37 ([D-946](../decisions.md#phase-2-requirements-september-to-november-2026)).

`mark_values_shown_first` refuses a value that the field does not hold, and writes a `FieldValue` version only for each value whose mark changes, so the marked values come first and no other value does ([UC-43 V4](../use-cases/UC-43.md)).

`delete_observation_field` and `delete_field_value` read the field with its values and its answers, refuse before they write, and write one record that supersedes the version in force ([D-265](../decisions.md#records-and-trust), [D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). A field's deletion is one record, since each value ends with its field and no record of a value is written. The following table gives the refusals in the order of the sequence diagrams, each with its boundary:

| Refusal | Refused when | Boundary the tests check |
|---|---|---|
| `InvalidInputError` | The field is «Cuántos» or «Tipo de observación», or the value is not one of the field's ([D-802](../decisions.md#phase-2-requirements-september-to-november-2026)). | A value of a fixed field is refused too. |
| `FieldOrValueInUse` (X1) | At least one answer names the field, or the value, on this computer; the message gives how many ([UC-43 E3](../use-cases/UC-43.md)). | An answer to a value is an answer to its field. A model's proposal and an answer to another field or value do not count. |
| `FieldHasCurrentDependents` (X2) | A field that is not retired depends on the field to delete ([UC-43 E11](../use-cases/UC-43.md)). | The deletion passes once the dependents are retired or deleted. A field with answers is refused as in use first. |

For example, a coordinator adds «Excava» to «Qué hace» by mistake, and her computer shows it unused. An annotator's answer that names «Excava» reaches the cloud a minute before the deletion. Every computer then keeps «Excava», the deletion stays in the history marked not counted, and the coordinator retires the value instead.

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | Decision |
|---|---|
| Given fields | PACHA derives the identifier of each default field and value as a UUID version 5, and a record identifier is a UUID version 7. The first change of a given field therefore names no superseded record, and its body says version 2. |
| Rule version | `ConsensusRule` is no data class yet, so `NumberFieldSetting.create` takes the identifier of the rule version in force, which the service reads from `consensus_rule`. |
| Signatures of the fields: time and place | `ObservationField.create`, `FieldValue.create` and `NumberFieldSetting.create` take the trusted time `made_at`, and `add_values` takes `added_at`, since a domain class never reads the clock. `FieldValue.create` and `add_values` take the place in the list, which the class diagram lacks ([UC-43](../use-cases/UC-43.md) shows the values in order). |
| The reading | `ObservationField` carries `values`, `dependents` and `answers`, derived from rows as `Individual` carries its photos. No record carries them. |
| Version in force | The reading gives the number, the record and the superseded record of the version in force, for the field and for each value. A field or value that PACHA gave and no record changed reads as version 1 and supersedes nothing. |
| Number field | `ObservationField` refuses a field of the kind number that is no `NumberField`, and a `NumberField` of another kind ([I-15](../domain-model/annotation.md#rules), C9 of [D-1066](../decisions.md#rules-of-the-code)). |
| Draft checks | `refuse_unfit_draft` raises `InvalidInputError` for a draft that the screen never offers: a second species field, a number without its unit, range or tolerance, or with a list, and an individual field with a list ([I-15](../domain-model/annotation.md#rules), [I-50](../domain-model/annotation.md#rules), [D-803](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Columns of other owners | The handlers never change `fixed`, `model_on`, `camtrap_column` or `models` of a field, since PACHA and Models and datasets own them. |
| The version she read | The contract names no argument for the version that she read, so the service keeps it in memory for each person and field, as Synchronisation does for a person's record. `_note_field_read` writes it when she opens the field's page, and her own save writes it again. |
| No read on record | A person with no read on record meets no `FieldChangedMeanwhile`, since nothing shows what she saw. |
| Dependencies | `depends_on` of None keeps the dependencies, and an empty set removes them all. |
| Texts | A text in the original language replaces the original and is never empty. A text in another language replaces or adds the translation, and an empty one removes it ([D-806](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A wording that is missing | A field without a description starts one with the text she wrote, in the language she wrote it. |
| Values of a species | `Species` is the value's first record, and a later version is a `FieldValue` record, since no change alters the taxon. The `species` row follows the record that carries the scientific name. |
| First record of a species | Annotation keeps it only as a `Species` of version 1 that carries the species' own identifier and its scientific name and that names no replacement ([D-1114](../decisions.md#how-the-coding-runs)). A changed copy of PACHA could otherwise offer a species that the Field register cannot read, and an answer that names it would protect no station ([D-949](../decisions.md#privacy-and-storage)). |
| Later version of a species | Annotation keeps it only when it writes each identifier as PACHA does, for the same reason. A version that a changed copy sends as a `Species` counts, and the Field register reads it too ([FR9-9a](field-register.md#how-other-modules-records-protect-stations-and-archive-deployments)). |
| Rank of a species | A name of two words or more is a species and a name of one word a genus, because the design gives no table of ranks ([D-293](../decisions.md#phase-2-requirements-september-to-november-2026)). A name that repeats the family, the order or the class of its own row takes that rank, so Felidae in a row of the family Felidae is a family. |
| Groups of a species | The class, the order and the family of a row of an update join no group. A species table's import writes one group for each that the list lacks, and the species joins the group of each rank that its row names ([D-768](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Headings of a table | The design names no heading, so PACHA reads those of `value_tables`, in Spanish and in English, whatever the capitals and the accents: name, definition, scientific name, class, order, family, IUCN category, national category, feeding guild and Camtrap DP term. A column of the name in each language gives the translation, and the language of the first column is the original. |
| Categories of a cell | A cell names a category by its English name, its code or its Spanish name. Any other text, such as «VU A2cd», gives no proposal and the row is added, since [UC-43](../use-cases/UC-43.md) V2.1 makes every column beyond the names optional. |
| Groups of one name | Two groups are the same when their rank and compared name are. Two computers that add one family at once keep two groups of that name, and a later table's species joins the one with the lowest identifier. |
| Names of fields | A name that another field holds refuses a row, as the guard of the contract says, unless a deletion of that field counts. The arrival judges the names of values only, so two computers that give a value and a field one name keep both. |
| Rows read back | `find_free_rows` returns the refused rows with the free ones, since the screen names them. `find_unlisted_families` is `_find_unlisted_groups`, since [D-768](../decisions.md#phase-2-requirements-september-to-november-2026) makes a group of each of three ranks. |
| Hidden fields | Neither command checks the field's readers (P5 of `add_field_values` and P4 of `mark_values_shown_first`), as `update_observation_field` does not. `list_observation_fields` shows a restricted field as hidden, so a person it does not admit cannot select it. |
| Proposals after a replay | `threat_category_proposal` is no rebuilt table, since later tasks write the state of a proposal from other records. The handler of a proposal takes the row of a species that lost its name away, and a deletion of the species takes it too, so a replay gives the rows of a fresh file. |
| Signatures of the changes | `revise`, `revise_values` and `FieldValue.revise` take the trusted time `made_at`, as `create` does, since a domain class never reads the clock. |
| The circle's walk | The walk lives in `field_rules.dependency_circle`, because a field holds only the identifiers of its neighbours. `list_dependency_circle` uses the same walk. |
| Rows that lack a cell | `get_value_import_result` gives «refused» as the names already in use ([UC-43](../use-cases/UC-43.md) V2.2), so `ValueImport.incomplete_rows` keeps each row without a name, or without a scientific name in the species field, with its reason. The class diagram has no such attribute, and no query gives those rows yet. |
| A species with no scientific name | No command adds a species without its scientific name, yet the arrival judges any record that passes its check. An empty text holds no name, so such a species never clashes on it. |
| The deletion's record | The record has the type of what it removes, as the contracts' `records` say, and a body with the key `removed` of `RemovalRecord`. `ObservationField.destroy` and `FieldValue.destroy` return a `Deletion`, not the `RemovalRecord` of the class diagram, whose own type could not be the record's. |
| A value's deletion is a `FieldValue` | A species ends with a `FieldValue` record too, as every later version of a species does. |
| An answer, not a proposal | The contract says `observations`, and the sequence diagram says «an answer or a proposal». [UC-43 E2 and E3](../use-cases/UC-43.md) let a model's proposals warn the person who deletes and say that answers block, so only answers block. |
| Rows follow the arrival | A deletion that still waits takes no row away, since the consensus rule judges an answer from the rows and every computer must hold the same rows then. The reads of `FieldReads` hide the field, its values and its name from the author at once. |
| The checks of the screen | The preconditions «the field is not hidden from her» and «she confirmed the proposals of a model in use» stay with the screen, as they do for an update. The code refuses a fixed field and a value of another field, which the screen never offers. |
| PACHA's own fields | A default field or value other than the two fixed ones is deletable; its deletion supersedes nothing and says version 2, as its first change does. A second handing of the founding record shows the versions again over its rows, so a deleted default stays deleted. |
| A dependency on a deleted field | A version that names in `depends_on` a field whose deletion arrived and counts adds no link to it, so a retired dependent keeps none. A deletion that still waits, or that lost to an answer, leaves the links as they are. |
| An answer after the deletion | The contract judges only the answers that arrived before the deletion, so an answer to a field or value that a counted deletion removed stays in the file, and no rule says what the sequence shows then. The planner may assign it. |
| Rows of other tables | A deleted field leaves its rows in `field_of_a_sequence` and in the per-field tables of later tasks. The open batches judge their sequences again without them, and a task that writes per-field rows deletes them with the field. |
| Names at arrival | The arrival judges the name of each value's creation and no name of a rename, so two computers may each rename a value to «Venado» ([I-72](../domain-model/annotation.md#rules)). No task yet judges a renamed field or a renamed value at its arrival, and the planner may assign it. |
| A value that someone else saved | The contract's `seen_record` is the record that a change supersedes, so a value that someone else saved moves no version of the field. The scene of [UC-43 E4](../use-cases/UC-43.md) is such a value, yet a rename saved over a value that another computer retired meanwhile meets no E4 and ends renamed and retired. |
| What a merge or a split leaves to the screen | `merge_values` and `split_value` refuse a fixed field, a field that takes no values and a value of another field, which the screen never offers. The precondition «the field is not hidden from her» stays with the screen, as it does for an update and a deletion ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| One sequence for two acts | `merge_values` and `split_value` share the service's `_replace_values`; they differ only in the values whose names the new ones may take. `_find_held_names` keeps its skeleton, since the rule of the table import (`sort_rows`) already holds the names. |
| A merge may reuse a name | The merge excludes the values it joins from the names in use, as the contract says, and a split counts the value it divides. The arrival cannot tell the two acts apart, so it frees the names of any value for the value that replaces it, and only the service refuses the old name in a split. |
| The link of a replaced value | A retired value keeps `replaced_by` in its body only when a merge or a split replaced it, and a later version of the value keeps the link. A link shows only between two values that both have a row, so a new value that lost its name leaves its old values retired with no link. |
| Groups of a new species | A new species joins the group of each rank that its row names, only when the list holds that group. The act writes no group, as the sequence diagrams show. |
| The settings of new species | Each new species gets a `SpeciesConsensusSetting` under the rule version in force, with no category and no mark when the values it replaces hold none. A merge takes the setting of the species with the worst category on either list, a sensitive one first, then the lower identifier ([D-946](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Who gives a new species its setting | `species_settings.py` works the row out again on every computer, from the rule version in force when the merge or the split was whole. The record of the setting decides nothing, since an expert signs it ([D-1114](../decisions.md#how-the-coding-runs)). |
| When a merge or a split was whole | The last record of the new species' lineage makes it whole at its arrival. The lineage is the species itself and every value that led to it through merges and splits, each with its first record and with the first version that names its replacement. |
| What a species shows until its lineage is whole | A new species shows no setting while the first record of a value of its lineage is missing on this computer, because a coordinator's next version of the rule would sign one without the mark ([UC-43](../use-cases/UC-43.md) V3). A mark that a replaced species passes on shows at once, since a changed copy of PACHA can name a replaced value that never arrives ([D-1114](../decisions.md#how-the-coding-runs)). |
| A new species that a later split replaces | PACHA works a species out after those that its lineage holds, so the last species of a chain of splits takes the mark even when its file arrives first ([UC-10 E11](../use-cases/UC-10.md)). A species that lost its name at its arrival passes the mark on too. |
| A later setting of a number field | A record of an expert gives a number field its range and tolerance only once, with the field ([D-932](../decisions.md#phase-2-requirements-september-to-november-2026)). A second one, or one that another person signed, shows nothing, since a later change belongs to a coordinator's version of the rule ([D-1114](../decisions.md#how-the-coding-runs)). |
| The setting stays with its version | A setting names the rule version in force when she wrote it. The next version holds the species only through the parameters that its coordinator signs ([UC-37](../use-cases/UC-37.md)), and passes on a restricted field's agreeing answers as it passes on a number field's, once the record of the setting has arrived. |
| Restricted means ended for a batch | An open batch asks a restricted field no more, and a lifting returns it. Batches of the coordinators' own that ask a restricted field ([D-1021](../decisions.md#phase-2-requirements-september-to-november-2026)) are a task of their own, and until it exists no open batch asks one. |
| Signatures of the acts on readers and values | `FieldValue.retire`, `ObservationField.retire_values`, `change_readers`, `blank_answers`, `ConsensusRule.add_species_settings` and `restrict_field` take the trusted time `made_at`, as `create` does. `blank_answers` takes the identifiers of the answers, since a field holds none, and returns `AnswerBlanking` versions in place of `Answer` objects. |
| The shape of a blanking | An `AnswerBlanking` is a version of the type `Answer` whose body holds `blanked`, the answer and its field and none of its values, so the shared folder can drop the text and keep the fingerprint ([D-953](../decisions.md#records-and-trust)). The answer keeps counting and the judge reads no blanking. |
| Her own acts | Each of the three acts notes in `SeenVersions` the version that she wrote, so her next update of the field meets no `FieldChangedMeanwhile` for a version that she wrote ([UC-43 E4](../use-cases/UC-43.md)). |
| Left to other tasks: the judge | The judge does not read `replaced_by` yet, so the answers under a merged value do not agree as answers of the new value, and a field Final under a split value does not stay Final at the rank that the new values share ([UC-43 V3](../use-cases/UC-43.md), [D-932](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The agreeing answers | While not every member reads the field, the judge asks the number that the last record to arrive set: a restriction's setting or a version of the rule ([D-955](../decisions.md#privacy-and-storage)). The arrival of the setting and a change of the readers judge the rows of the field again ([D-370](../decisions.md#records-and-trust), [D-1091](../decisions.md#design-points-fixed-before-the-code)). |
| A lifted restriction | A later version of the rule takes over the number of a field whose restriction was lifted only where the version that it replaces also set one, and the judge ignores that number. The number of a restriction alone does not pass on. |
| Left to other tasks: the folders | Synchronisation moves the answers (task S12) and [blanks them](synchronisation-and-membership.md#how-a-blanked-record-leaves-every-computer), and Models and datasets [counts the blanked values of a dataset version](models-and-datasets.md#what-the-acts-of-other-modules-change-uc-08-uc-14-uc-34-uc-43) when a person reads it. An answer that was written before the mark and arrives after the blanking is not blanked, since the blanking names the answers that this computer holds. |

### How the pages of the observation fields read

The queries of the screen of [UC-43](../use-cases/UC-43.md) read the fields, their values and the effect of a change, and they write nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `pacha.annotation.field_queries` holds the reads that no entity gives, and `pacha.annotation.field_use_views` reads the other modules through their read-only views ([D-1038](../decisions.md#technology-of-the-modules)). The following table gives each point that the code decides beyond the design:

| Point | What the code does |
|---|---|
| Restricted fields | The page of a field whose mark does not admit the person who asks gives its names, dependencies and mark, and no values ([D-955](../decisions.md#privacy-and-storage)). `get_name_holder`, `count_proposals_naming`, `get_field_as_asked`, `get_value_import_result`, `get_value_change_result` and `get_removal_summary` refuse such a person for that field. |
| Listing | `list_observation_fields` marks such a field as hidden and leaves its two counts of values empty, since UC-43 shows a restricted field without its values or their counts ([D-955](../decisions.md#privacy-and-storage)). The contract of the operation counts the values of every field, so the code follows the use case. |
| Who holds a name | A field's own name does not clash with itself, and a value that a merge or a split replaced answers after one that stands. A new field learns only of values of fields that she may see. |
| Her last act | The three queries of a value change, a value import and a removal give a person her own last act since the core started, because no record names such an act as a whole. A restart of the core loses that act, and the query then answers that no such act is at hand. |
| A deletion's summary | A field's deletion lists the open batches that still ask it, with the sequences that they held or completed, so a batch that dropped it at a retirement or a restriction stays out. A value's deletion lists none, since a batch asks a field and never one value ([UC-43 Delete](../use-cases/UC-43.md)). |
| Earlier names | The earlier names of a value come from its chain of versions, oldest first. A value that PACHA gave has no creation record, so its founding name, which PACHA ships, comes first ([D-1098](../decisions.md#design-points-fixed-before-the-code)). |
| Proposals | `count_proposals_naming` counts the proposals of the model that Models and datasets' view calls current ([D-852](../decisions.md#consensus-and-review)). |
| Restriction warning | The warning lists every dataset version that carries the field and every package with the field among its observation tags, since PACHA cannot recall a package ([D-953](../decisions.md#records-and-trust)). The views behind it, `DatasetVersionReading` and `PackageReading`, give a `name` each, since the class diagrams name both types without fields. |
| Answers to move | The same readers move no answer, and other readers move every answer of the field, since each set of readers has a folder of its own ([D-955](../decisions.md#privacy-and-storage)). |
| Time of a blanking | `list_backups_holding_field_answers` takes the latest act that blanked answers of the field, whether it arrived and counts or still waits in this computer's outbox. A backup place that ran before that time, or never ran, still holds them ([UC-43 E8](../use-cases/UC-43.md)). |
| Class diagram | The reads use the stored attributes, so `FieldValue.get_retired` and `get_name`, `ObservationField.get_dependents` and `circle_through`, and `RemovalRecord.summarise` are not built. |

### How open batches follow their fields

An open annotation batch keeps the fields that its record named in `annotation_batch.recorded_fields`. The rows of `annotation_batch_asked_fields` follow from them and from the versions of those fields that arrived, so every computer that holds the same records asks the same fields and frees the same sequences, whatever the order of arrival ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026), [D-805](../decisions.md#phase-2-requirements-september-to-november-2026), [D-370](../decisions.md#records-and-trust)). `pacha.annotation.batch_fields` holds the rules, which read no file, and `pacha.annotation.batch_recount` writes the rows. The following table gives each rule:

| Rule | What the code does |
|---|---|
| A field ends | A field whose retirement or deletion arrived and counts, or whose version in force restricts it, is not asked: `FieldRows.history` reads a restricted field as ended ([UC-43 V5](../use-cases/UC-43.md)). Its lifting returns it to the batches that recorded it, as row «A change that is undone» says. |
| A dependency is new | A field that an asked field depends on now, and did not when it was made, is asked with the fields it depends on in turn. The batch asks it at the level of the batch, and the readers skip it on each sequence where it is Final, which is «wherever it is not Final» ([UC-43 Update step 4](../use-cases/UC-43.md)). |
| A dependency is old | A field that an asked field depended on and no longer does leaves, unless another asked field still leads to it. The record does not tell the fields that the coordinator chose from those that PACHA added for their dependencies, so a chosen field that only the changed field led to leaves too, and the planner may reopen the point ([D-1114](../decisions.md#how-the-coding-runs)). |
| Which batches read again | Every field record makes every open batch read its fields again, since a version of a field that the batch neither recorded nor asks can change what a recorded field leads to. Only a batch whose rows changed judges its sequences again ([UC-43 Update step 4](../use-cases/UC-43.md)). |
| A given field's dependencies | A field that PACHA gave depends on the fields that the founding's defaults name until a version changes them, found by the Camtrap DP column that only they carry. A batch that asked the sex and the species for it therefore stops asking the species once the sex depends on the height ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1098](../decisions.md#design-points-fixed-before-the-code)). |
| A sequence is complete | A sequence whose asked fields are all Final, answered not visible or closed by an expert as not decidable is complete, and the rule reads the fields and the removals that arrived, since a waiting record changes nothing ([D-269](../decisions.md#consensus-and-review), [D-370](../decisions.md#records-and-trust)). The batch frees the sequence: its membership ends with the reason «complete» at the stamp of the arrival that completed it, and `annotation_batch.sequences` loses it. |
| Home of the complete rule | `is_complete` lies in `pacha.shared_kernel.sequence_states`, and Annotation calls it from there. The kernel imports no module, and its view `FieldOfASequenceView` applies the same rule when it counts a deployment's sequences by state for the Field register ([C14 of D-1066](../decisions.md#rules-of-the-code)). |
| A sequence returns | A sequence stops being complete when a new dependency is not Final on it, or when the judge leaves one of its asked fields open, and its membership then holds again with no end and no reason. A coordinator's freeing and a withdrawal end a stay with their own reasons, and this rule never changes them. |
| Which batches free | Only an open batch whose asked fields differ from its record's frees a sequence. A batch that asks what its record named keeps a sequence that its answers completed, as before, since [UC-06 E2](../use-cases/UC-06.md) leaves that freeing to a task of its own and a late answer of an assignment still reaches the sequence. |
| A change that is undone | A batch whose asked fields come back to its record's holds again each sequence it freed, even one whose asked fields are Final, since the freeing applies only while the asked fields differ from the record's. [UC-43 Update step 4](../use-cases/UC-43.md) says the batch judges each sequence again after a change of dependencies, so the planner may reopen the point. |
| The first record's fields | `recorded_fields` keeps the fields of the batch's first record, and every field record reads the asked fields from it. A later task that lets a batch version change the fields it asks ([UC-06](../use-cases/UC-06.md)) must write this column too, or the next field record reverts the batch to its first fields. |
| When the batch judges | A field record, a batch record, a membership and each judged answer make an open batch judge, once the record arrived; a waiting record changes nothing ([D-370](../decisions.md#records-and-trust)). A batch that is cancelled or deleted keeps its fields and its stays, so a second handing of any of these records finds the rows as they are (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A batch whose records wait | A batch or a membership whose record still waits exists on its author's computer alone, so `annotation_batch.arrived` and `batch_membership.arrived` stay false until it arrives, and the stay frees its sequence only once both records arrived. A retirement that arrives first therefore frees nothing on the coordinator's computer, and the sequence ends at the arrival of the later record, as on every other computer ([D-370](../decisions.md#records-and-trust), C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| What stays as it was | The freeing changes no assignment and no batch state, since no task makes a batch Complete yet. The rows of `field_of_a_sequence` that name an ended field stay. |

For example, an open batch of 100 sequences asks the species and «Largo de la cola», and the species is Final on 30 of the sequences. A coordinator retires «Largo de la cola», and the retirement arrives. The batch then asks the species only, frees the 30 sequences with the reason «complete», and holds the other 70, whose species is still to answer.

### How a merge, a split and a restriction travel

`merge_values` and `split_value` add the new values as an update does, retire the old ones with a version that names the new ones, and, for the species field, write a setting for each new species. Every computer, the author's own included, takes that species' categories and mark from the species replaced and never from this record, so a false or missing setting opens no station. `restrict_observation_field`, `change_field_readers` and `lift_field_restriction` write one version of the field with its new readers. A restriction also writes the agreeing answers as a setting and, when the coordinator blanks, one version of each answer to the field. The following table gives the refusals; each leaves nothing written:

| Error | When | Note |
|---|---|---|
| `InvalidInputError` | A merge or a split breaks a rule of the screen: the field is fixed or takes no values, a value to retire is not the field's, a merge retires none, a split adds none, or a new value lacks its name, or its scientific name for the species field. A restriction breaks one when the field is fixed or restricted already, the readers are every member, or the agreeing answers lie outside 1 to 10, and a change of readers or a lifting when the field is not restricted. | The screen never offers these ([D-802](../decisions.md#phase-2-requirements-september-to-november-2026), [D-955](../decisions.md#privacy-and-storage)). |
| `NameAlreadyHeld` (X1) | A field, another value, or another species holds a name of a new value, or two new values share one ([UC-43 E1](../use-cases/UC-43.md)). | A merge leaves out the values it joins, and a split counts the value it divides. |
| `RestrictionWarningNotConfirmed` (X1) | The field has answers on this computer and she has not confirmed the warning ([UC-43 E8](../use-cases/UC-43.md), [D-953](../decisions.md#records-and-trust)). | A model's proposal is no answer. |
| `DependentFieldsNotRestricted` (X2) | A field that is not retired depends on the field and has other readers than the ones she chose ([UC-43 E12](../use-cases/UC-43.md)). | The message names the dependents. |

An answer that arrives after the restriction stays in the history and does not count, when the readers that the field had at its arrival do not admit its author ([UC-02](../use-cases/UC-02.md) E15, [D-955](../decisions.md#privacy-and-storage), [D-1091](../decisions.md#design-points-fixed-before-the-code)). Its reason is `RoleOrAccessEnded`, and her answers on the other fields keep counting. `annotation/restricted_answers.py` judges it before the answer closes an escalation or gives a refused field its arrival. The handlers of an answer and of a field's row both call it, and an answer that arrives before its row closes nothing until the row arrives, so the order of the two records changes no verdict. An answer that a coordinator counted again stays counted ([CE-7](../use-cases/common-exceptions.md#ce-7), [D-900](../decisions.md#phase-2-requirements-september-to-november-2026)). No operation blanks such a late value yet ([D-953](../decisions.md#records-and-trust)), so the last steps of the E15 scenario are pending.

For example, a coordinator restricts «Madriguera», which holds 120 answers, to the coordinators with two agreeing answers, confirms the warning and blanks. Her computer writes the new version of «Madriguera», its setting of two agreeing answers and 120 `Answer` versions, each of which supersedes the answer's first record. Once the records arrive, the open batches ask the field no more, and each of the 120 answers keeps counting and shows `blanked`. Synchronisation then moves the answers' texts out of the shared folder, as the tasks S12 and S13 build ([D-955](../decisions.md#privacy-and-storage)).

## How a coordinator reads what she needs to assign batches

The fifteen queries of [UC-07](../use-cases/UC-07.md) and of [UC-52](../use-cases/UC-52.md) V8 read Annotation's own file, and the people through the people view, and change nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Their rules sit in four modules: `pacha.annotation.distribution` holds the pure rules, `distribution_reads` the reads of assignments and answers, `batch_needs` the answers that each open field still needs, and `consensus.limits` the places of a batch. The enforcement point checks who asks ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)), so each query checks only the identifiers beyond her. The following table says what each query reads:

| Query | What it reads |
|---|---|
| `list_batches_to_distribute`, `get_batch_to_distribute` | The batch's summary, its needs, its silent assignments, its open fields and its hold off the offer. |
| `list_batch_needs` | The answers still needed, by the rule's judgement of each open field, and the people that the batch may still take, by the count of its places. |
| `list_assignable_people` | The active people who may take the batches' kind, with their roles, open load, specialties, access end and time limit. |
| `list_refused_people`, `list_room_warnings`, `list_excluded_batches` | The people, the disks and the batches that the checks of `assign_batch` refuse. |
| `list_batch_field_needs`, `list_finality_warnings` | The doubtful fields of a review batch, with their need and with the Final ones. |
| `list_issued_assignments` | The assignments that are Issued and count. |
| `list_silent_assignments`, `get_last_answer`, `list_batches_with_open_fields` | The notices of [UC-07](../use-cases/UC-07.md) V6 and V8, and the last answer of a person. |
| `get_answer_summary`, `list_person_answers` | One person's answers beside the others', for the keep-or-discard choice and [UC-52](../use-cases/UC-52.md) V8. |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| Who the view lists | `PeopleView.get_active_people` returns an `ActivePerson` for each active person, because the class diagram's `Person` holds no identifier and no roles. A specialist's access end and time limit come from her specialist grant in force. |
| Nobody can take the batches | `list_assignable_people` raises `NobodyCanTakeBatches` only when no active person holds any role that the batches take, as X1 of the contract says. A selection of both kinds with people for each kind but nobody for both lists nobody. |
| Open load | The load counts the assignments that are Issued or Being worked and count, of any kind. The contract's text rejects only Complete, which would count a Cancelled assignment as open. |
| People a batch may still take | `list_batch_needs` gives [the places of the batch](#how-pacha-counts-the-places-of-a-batch) that its people leave free, and never fewer than 0 ([D-541](../decisions.md#phase-2-requirements-september-to-november-2026), [D-901](../decisions.md#phase-2-requirements-september-to-november-2026)). A batch before any rule needs nobody. |
| A field with no row | A field that no answer gave a row counts as an ordinary species, as the first step of the use case says. A field with several rows gives a need for each row that is not Final. |
| Needs of a review batch | A review batch leaves out an animal that nobody doubted and adds one expert for each Final row that still waits for one ([UC-07 V1](../use-cases/UC-07.md), [D-731](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The rule's reading | The stored column of a row serves the lists, and only `list_batch_needs` judges the answers again. Its answers still needed waive no absent expert, while its people do, since the count of the places reads the experts on hand as the arrival of a take does. |
| The refusals | `list_refused_people` runs the checks of `assign_batch` in its order and places each person who passes, so the people named after her meet her place. It gives `AccessEnded` when the batch takes specialists and her specialist grant ended or was removed, which `PeopleReads.has_lost_specialist_access` reads, and `RoleMissing` for a person who never held the role ([UC-07](../use-cases/UC-07.md) E2). |
| The room | A disk is known only on this computer, so `list_room_warnings` warns of the person whose computer this is and never of another. The `MediaView.free_room_of` method stays a skeleton ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Who changed a batch | The file keeps no author of a deletion or a cancellation, so `list_excluded_batches` gives `changed_by` only for a partition lock. It never gives `BatchChanged`, since no row tells a changed batch from a deleted one. |
| Batches to distribute | The list holds the open batches with a field left, a locked batch included, which `list_excluded_batches` then reports. A batch with nothing left to answer is left out of the list, and `get_batch_to_distribute` still reads it. |
| Minutes still needed | The minutes are the answers needed times the organisation's median time of one answer, which is the time of a sequence on a person's screen divided by the answers she gave on it ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). A batch that asks two fields of a sequence therefore counts that sequence's time once, and no timed answer gives 0. |
| The notice of V8 | The people are those whose assignment is Issued, Being worked or Complete. A batch is listed when no holder has a field left in the sequences that her assignment covers, and an open field with a row still needs answers. |
| The notice of V6 | An assignment is silent from the notice's last day on: 14 days after its last answer, or after its issue when its person never answered. Only an assignment that counts and is Issued or Being worked is listed, oldest first. |
| The summary | Her match is the share of her answers that equal the leading answer of the others, and the others' match compares each other answer with the leading answer of the rest. A review assignment compares only with the other experts. |
| Keep or discard | A one-sided test at 5% with both shares pooled gives the suggestion ([D-549](../decisions.md#phase-2-requirements-september-to-november-2026), [D-967](../decisions.md#phase-2-requirements-september-to-november-2026)). PACHA cannot judge yet when even a person who matched nothing would not differ by more than chance. |
| The answers listed | The list holds her answers that count now, those that differ from the leading answer first. A tie among the others gives no leading answer, and the answer does not differ. |
| Answers that stay hidden | An answer on a field that is not Final stays out of the list while the coordinator holds the expert role ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)) or still has to answer the sequence in a batch she holds ([D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). Her own answers, a Final field and a field she showed on purpose stay in. |
| Places of a review batch | A review batch takes experts and specialists only, so its fields count the further experts whom their votes take. The annotators who answered before the field went to the experts fill no place ([D-545](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Field needs and warnings | `list_batch_field_needs` lists the rows that `DoubtRows.held_by` gives for each held field, a Final one included. It raises `ReviewBatchNothingLeft` when no row asks an expert, and `ValueError` when the batch holds no field, which breaks P2. |
| Finality warnings | `list_finality_warnings` lists the Final rows among the rows that `DoubtRows.held_by` gives, as the contract says, and checks only that the people named exist. |
| Scenarios that pass | UC-07 V6, V8 and V9 and UC-52 V8 pass whole, and each answer reaches the file through `record_sequence_answers` and the bus, as an annotator's computer sends it. V9 arranges the hold off the offer with `hold_off`, since no merged task writes the record that a hand-back for a media problem leaves. |
| Who is told | A person newly named finds her assignment through `get_open_assignment`, and a person whose assignment changed reads why through `get_assignment_notice`. The steps «PACHA tells ...» of main, V1, V2 and V5 read these two queries, since no contract gives the Desktop shell a reaction to the records of the act. |
| Scenarios that wait for the media | UC-07 main, V1 and V2 run through the notice of each person and report pending at the step that moves the media of the batch. That step waits for a world that joins Media to Annotation, because Media moves the files in the core (MA6 of [the Media design](media.md#when-media-reach-and-leave-a-computer)). |
| Scenario of the discarded counts | UC-07 V5 passes whole. The save takes an answer to each field that the batch asks, so the annotator gives the species again beside each new count. |
| Scenario V3 | UC-07 V3 arranges its review batch with the commands of the module. A version of the rule marks the bear and the tapir sensitive, annotators answer, the consensus rule queues the 21 fields as «Especie sensible» ([D-944](../decisions.md#phase-2-requirements-september-to-november-2026)), and the partition cuts the batch. |
| Who is refused among too many | A naming holds a set of people, with no order. When they are more than the rule needs, PACHA refuses those whose identifiers sort last ([UC-07 E7](../use-cases/UC-07.md), [D-1114](../decisions.md#how-the-coding-runs)). |
| Scenarios of other tasks | UC-07 V7 waits for task #460, and the last two steps of E7 wait for tasks #732 and #733, which count the people that a batch takes. E8 waits for the record that carries a shortfall report to the coordinators' computers, which no task builds ([QR8](media.md#what-the-queries-on-media-and-the-freeing-of-space-decide-beyond-the-design)). |
| Warning of V3 | The contract of `list_finality_warnings` returns the fields of the review batch that are Final. The step «PACHA warns, without blocking, that Petra alone cannot make those 8 fields Final» asks for the fields that still need two experts, so V3 reports pending there until the planner decides which reading it keeps ([D-1114](../decisions.md#how-the-coding-runs)). |

## How a coordinator consults sequences, the review queue and what to start

The eight queries of [UC-52](../use-cases/UC-52.md), of [UC-51](../use-cases/UC-51.md) V4 and of [UC-33](../use-cases/UC-33.md) E6 read Annotation's own file and change nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The sequences, their media and the places come from the other modules through the port `ConsultReads`, which `ConsultViews` serves over their read-only views ([D-1038](../decisions.md#technology-of-the-modules)). The pure rules sit in `pacha.annotation.consulting` and the reads of the file in `consult_reads`. The enforcement point checks who asks ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)), so each query checks only the identifiers beyond her. The following table says what each query reads:

| Query | What it reads |
|---|---|
| `get_sequence_listing` | The sequences of the scope, each with its fields, proposals, batches, queue entries and answers, filtered and ordered by the rules. |
| `get_sequence_view` | One sequence with its media, boxes, place, proposals, fields, batches, doubts and history. |
| `get_review_queue` | The entries that still wait in the review queue, with the open review batch that holds each field. |
| `list_uncarried_filters` | Nothing: the filters that a partition cannot carry follow from the filters and the kind of partition. |
| `get_batch_progress` | The fields that the batch asks, with the state of each in the sequences or the doubtful fields that the batch counts. |
| `list_conversation_messages` | The messages of one row of a field of a sequence. |
| `get_what_to_start` | The batches on offer to the person, with the recommendation of the offer ([UC-01](../use-cases/UC-01.md), [D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `list_answered_sequences` | The sequences of a request to run models that carry a current answer of a person. |

The code decides the following points that the design leaves open. The planner may reopen each ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does |
|---|---|
| The port | The class diagrams give `MediaView.sequencesInScope`, `describe` and `ModelView.currentIsUntested` no signature that fits a listing's scope, so `ConsultReads` states them ([C12 of D-1066](../decisions.md#rules-of-the-code)). `SequenceView.rows_of` and `of_cards`, `DeploymentView.place_of` and `ModelsView.current_is_untested`, `a_run_follows_an_import` and `runs_over` serve it. |
| The code of a sequence | Media keeps no code for a sequence. The code is the label of its card and its place among the card's sequences in the camera's order, from 1, such as `KUY03_R1-0415`. |
| The scope | The levels of a scope join as alternatives: a survey covers its deployments, a station every deployment that stood there, and a released set its sequences. A period then bounds the day each was taken, and a deleted deployment covers nothing. |
| The filters | A listing keeps the sequences that pass every filter set. A code matches without case or edge spaces, the filter for an unverified medium counts an unverified or unreadable medium, and day or night follows the partition's rule ([D-981](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The difficulty of a sequence | The class is that of a batch of the sequence alone: the mean of its night share and of 1 when the model is very unsure of it, cut into thirds ([D-328](../decisions.md#phase-2-requirements-september-to-november-2026)). A night sequence, with night media in half of its timed media or more, is still easy while that share is under two thirds and the model is not very unsure of it. |
| A difficulty outside 0 to 1 | The listing and the partition refuse it as invalid input before they judge a sequence. |
| Filters that wait | The species, the type of observation, the basis of the species and the field state need answers that other tasks write, so the listing raises `NotImplementedError` as the partition does. |
| Nothing matches | Each filter that is set is dropped alone, and the one whose absence brings back the most sequences is named with that count; among equals the first in a fixed order wins, so every computer names the same one. When none brings a sequence back, the scope itself is named with 0. |
| The orders | Every order breaks its ties in the camera's order. A sequence that no model has run on comes last when the confidence sorts lowest first. |
| The best proposal | The highest confidence wins, then the smaller model identifier, then the smaller value. A proposal with no probability counts as 0 and a proposal with no value shows the model's own category. |
| A field with several rows | A field answered for each animal has a row for each track. The field is Final when every row is, Unannotated when none has an answer, and Open otherwise. |
| The rows of a field view | `fields_of_a_sequence` names every row that the view merges. The consensus rule page passes them to `open_field_answers` ([UC-37](../use-cases/UC-37.md), [D-744](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| What the view hides | The view always gives the count of counted answers, and it gives who answered only where `readable` allows ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). Whether the answers agree shows only while the coordinator is not a blind expert. |
| The history | The history holds the camera's shot, the import, one run of a model, each entry into a batch, each answer that arrived with the reason it does not count, and each opened reply ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). Two events at one instant keep a fixed order. |
| The authors in the history | The history reads the same `readable` result as the fields. An answer or a reply on a field whose authors she may not read keeps its time and its batch and leaves its person empty. |
| Media | `media_unavailable` is false only when this computer holds every file of the sequence that can still come, and at least one can ([UC-52](../use-cases/UC-52.md) E3). A lost, erased or binned file therefore raises no flag beside files that are here ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Why a sequence has no proposal | A sequence has no reason when its view shows a proposal, or when a finished run read it with a detector that is current now. With no proposal to show and no run of a current detector over it, a sequence that no run listed reads `ImportedBeforeAutomaticRun` while a job has a current detector, and every other one reads `WaitingForNewCurrentModel` ([UC-52](../use-cases/UC-52.md) V9, [D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A recompute | The reason reads only the runs with the usual settings and only the proposals that the view shows. So another person's recompute neither explains nor fills the sequence, and everyone else keeps the usual result ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A current run that left no answer | When the runs of a current detector over the sequence left no answer, it reads `RunCancelled` if every one failed and the last was cancelled. It reads `RunNotFinished` in any other case, such as a finished run that could not read its media ([UC-33](../use-cases/UC-33.md)). |
| The place | The height is the station's altitude to the nearest 100 m, a half rounding up ([D-874](../decisions.md#phase-2-requirements-september-to-november-2026)). A station with no altitude has no height and one with no position has no coordinates, and the rest of the view stays ([UC-21](../use-cases/UC-21.md) E2). |
| The model's mark | The screens say «sin probar» while the current model of a job that makes proposals is untested. A detector draws boxes and makes no proposal, so its mark does not count ([D-851](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The speed | Each read runs once for the whole scope, and the listing groups its rows by sequence in one pass, so the time grows with the rows and never with their square. A nightly benchmark holds the listing of 4,000 sequences to the 2 s of QA-6, and a larger scope takes longer, since the design does not say whether the 2 s covers a whole survey or one page of it. |
| The review queue | The lines come oldest first, and the wait is never negative. A field held by an open review batch reads as held whatever else it needs, then «necesita otro experto» ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)), then waiting outside a batch. |
| The batch of a line | Several open review batches may hold one field, and the line names the one with the smallest code, so every computer names the same one. |
| The progress | A field is Done when every counted sequence has it Final, Answered when one has an answer, and Missing otherwise. An annotation batch counts the sequences it holds and those it freed as complete, and a review batch counts its held doubtful fields. |
| The conversation | The messages of one row of a field come together, since a flag names one field of one animal ([D-749](../decisions.md#phase-2-requirements-september-to-november-2026)); a refused message stays out, and an erased one shows no text ([D-957](../decisions.md#phase-2-requirements-september-to-november-2026)). `readable` judges that row alone, and `ConversationNotReadable` refuses a coordinator whose answers on it stay hidden. |
| What to start | A review batch counts as on offer and is never the recommended one, since it has no priority. The annotation batches follow the offer's recommendation. |
| Scenarios that pass | Every flow of [UC-52](../use-cases/UC-52.md) passes, and so does [UC-51](../use-cases/UC-51.md) V4. |

## How a person and a coordinator read hand-backs, batch changes, agreement and priorities

Fourteen queries of UC-05, UC-06, UC-09, UC-20 and UC-42 read Annotation's own file and, for the ranking and the offer, the Media and Models views. They change nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The rules that shape a result live in `annotation/assignment_reports.py` and `agreement.py`, and the reads in `assignment_reports.py`, `batch_changes.py`, `prioritising.py` and `agreement_report.py`. The code decides the following points, which the design leaves open:

| Point | What the code does |
| --- | --- |
| How an assignment closed | `get_assignment_closing` reads the closing row that counted, whose reason is the hand-back's, the reassignment's or the cancellation's. A Complete assignment has no row, so its `completed_at` answers; an assignment that still works breaks the screen's order and answers 422. |
| What a hand-back keeps | `get_hand_back_preview` refuses a Complete assignment before a closed one, so a Complete assignment of a cancelled batch says Complete. `answered` counts the sequences with an answer that counts, and the fields for a review batch ([UC-05](../use-cases/UC-05.md) V2). |
| Warning and reasons | `outbox_warning` holds while an answer of hers has no arrival stamp. «Her time ran out» is listed only for an assignment with a time limit, since only PACHA gives it ([D-511](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The window's state | `open_sequence` of `LocalWork` is the sequence [left open](#how-pacha-keeps-the-answer-that-she-has-not-saved) that she changed last, and `open_field` the field [left open](#how-pacha-keeps-the-work-that-a-reviewer-has-not-saved) that she changed last. |
| What a hand-back left | `get_hand_back_result` counts the answers that still count, reads the batch's offer as the offer lists do (its flag, and not held off by a media problem), and reads the bytes of the batch on this computer from Media ([D-903](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The report on work | Reading by person orders by the holder's identifier, and by batch by its code, as the contract says. An assignment is past the notice from the day it reaches the notice's days without an answer, counted from its issue while it has none ([D-519](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Identifiers in the report | A row of the report on assignments names its assignment, its holder and its batch by identifier, because the acts that start from a row send identifiers. The discard of a Complete assignment's answers starts from this read, since no other gives a coordinator that assignment ([UC-07](../use-cases/UC-07.md) V5, [D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Escalations in the report | An escalation has no batch of its own, so its row names the review batch that its fields last left by an escalation, this one or an earlier one. Its progress counts the fields that the holder answered over those that the holder received. |
| The history of a batch | A batch shows while one of its assignments fits the person and the state, and its history lists every hand-back that counted, whatever state or period was asked ([D-857](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The result of a change | `batch_act` gains `author` and `mark`, so her latest act is hers, and a later act that lost names the kind of the act that counted first. A discard of answers is no judged act, so its rows prove it; a change with no row at all is not counted yet ([D-370](../decisions.md#records-and-trust)). |
| Batches a split made | The deleted batch and the batches that a split or a merge made share no stored link. A batch that is not deleted counts as made when it holds a sequence or a doubtful field of the deleted batch since the instant of the deletion ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| The preview of a change | A split or a merge shows provisional identifiers and codes, made by the rule that makes the real ones ([D-348](../decisions.md#phase-2-requirements-september-to-november-2026)). A held batch, a take-out of every sequence and a move of one batch are refused as the command refuses them. |
| The ranking | `ModelReads` serves the current and comparison models, the detector's threshold and the stored results, and `MediaReads` the sequences that can be ranked and the counts left out. X1 comes before X2, a size of 0 is refused, and the threshold is the current detector's or 0.2 without one ([D-965](../decisions.md#consensus-and-review)). |
| The views | `MediaView.rankable` and `excluded_sequences` read Media's file, and `ModelsView.current_species_model`, `comparison_model`, `usual_detection_threshold` and `summary` read Models' file, each opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The core wires the Models view into Annotation, and `excluded_sequences` takes the scope's sequences, which Annotation reads through the Field register's view. |
| A sequence of mixed unusable media | A sequence whose media all lie in «Papelera», are erased or are retained, but not all in one state, has nothing to show, so it stays out. The contract names no reason for a mix, so the first of «Papelera», erased and retained that any medium has gives the reason ([UC-20](../use-cases/UC-20.md) E6.1). |
| What no table stores yet | `ModelsView.ranking_scores` returns no sequence, since the file of Models and datasets keeps no probability that a run gave a sequence: the proposals that carry it await task #666. A ranking therefore reports «no stored result» for every sequence, and UC-20 main, V1 and E4 wait for that task. |
| Sets and held sequences | A set holds its sequences until a coordinator first cuts it into batches ([D-868](../decisions.md#phase-2-requirements-september-to-november-2026)). A sequence held twice names the first open batch by code and the set released first. |
| End of a released set | The record of each batch cut from a set names the set in `cut_from`, so every computer reads that set as ended, in whichever order the two records arrive. A cut whose record does not count gives the set back ([D-370](../decisions.md#records-and-trust)). |
| Locks on an ended set | A coordinator's second lock on a set holds after a cut ends the set, until the lock lapses ([D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). `list_scope_locks` and `get_lock_conflict` name the set from that lock, which keeps the sequences that it covered ([D-535](../decisions.md#phase-2-requirements-september-to-november-2026), [D-868](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The method of agreement | Each field gets Krippendorff's alpha at its level: nominal, ordinal or ratio ([D-350](../decisions.md#phase-2-requirements-september-to-november-2026)). The behaviour gets one alpha for each value, asking only whether it is present ([D-794](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Units and answers | A unit is one field row, and the answers that count are the current ones of annotation batches that arrived. Discarded, review and Superseded answers are left out and counted apart, and an unknown is no answer ([D-531](../decisions.md#phase-2-requirements-september-to-november-2026), [D-967](../decisions.md#phase-2-requirements-september-to-november-2026), [D-728](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Interval and mark | The interval re-picks the scope's sequences 1,000 times with a seed made from the field and the sequences, so a run repeats ([D-366](../decisions.md#phase-2-requirements-september-to-november-2026)). The mark reads its lower end at 0.800 and 0.667 ([D-795](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Smallest sample | The design cites Krippendorff's guidance without a formula, so the code uses z² (1 + a)(3 − a) / (4 m (1 − a) p (1 − p)) with z = 1.645 and a = 0.800. A field with fewer sequences shows its alpha with no interval and no mark, and the planner may reopen the formula ([D-1114](../decisions.md#how-the-coding-runs)). |
| Pairs of a blind batch | [UC-09 E1](../use-cases/UC-09.md) counts the people who answered a sequence. Each person of a blind batch draws tracks of her own, so two of them share no field row ([D-796](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Observers in the smallest sample | The design does not say how to count the observers m when sequences have answers from different numbers of people. The code takes m as the most answers on any one sequence, so one sequence with three answers among thirty lowers the smallest sample from 35.72 sequences to 23.81. |
| What others answered | A coordinator who is also an expert gets the alphas and `withheld` in place of the disagreeing sequences, the confused pairs and the lines of values that give no alpha ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The box score | It reads the boxes that people placed in the blind batches of the scope, never the filled ones, and averages the alpha of ten overlap lines, weighted by animals ([D-796](../decisions.md#phase-2-requirements-september-to-november-2026), [D-800](../decisions.md#phase-2-requirements-september-to-november-2026)). The chance of a failing pair at each line comes from the pairs of two people's boxes on different photos of the same batch. |
| Matching animals | Two tracks of two people are one animal when their boxes overlap by half on a photo that both boxed ([UC-37](../use-cases/UC-37.md)). The pair with the highest overlap joins first, and the overlap of an animal is the mean over the photos that both people boxed. |
| Tracks that nothing matches | The design names no rule for them. Two such tracks of two people that share no photo count as one animal whose boxes sit on different photos, and every other counts as boxed by one person, even when another person boxed a different animal on the same photo. |
| Pairing of left-over tracks | The left-over tracks form as many pairs of two people that share no photo as they can, so the same drawing gives the same count whatever the identifiers. A maximum matching, Edmonds' blossom algorithm through networkx, finds the most pairs, and its time grows with the cube of the left-over tracks. |
| Large batches | A batch with more than 200,000 pairs of boxes from different photos compares one pair in every n, from the first, where n is the least number that brings the count to 200,000 pairs or fewer. The same pairs then serve on every computer, so the score repeats, and the design names no limit of its own. |
| Left to other tasks | The keep-or-fix alpha and the shares of boxes kept and corrected stay empty, since no merged operation stores which detector box two people kept or changed ([D-799](../decisions.md#phase-2-requirements-september-to-november-2026)). The track agreement stays empty since none stores whether a person judged a track a real animal, and the figure recorded on a dataset version waits for [UC-08](../use-cases/UC-08.md). |
| Scenarios | UC-05 main, V1, V2, V3, E2 and E3, UC-06 V2, V3, V7, V8, V9, V10 and V11, UC-09 E2, UC-20 E6 and UC-42 main, V2, E1 and E2 pass. In UC-06 V2 Media imports the card again in a world of its own, and the fake reads then report the sequences that it made. |
| Scenarios that wait | UC-06 V6 waits for the command that counts discarded answers again. UC-09 main, V1 to V3 wait for the figure recorded on a dataset version, the keep-or-fix alpha and the record of a reveal. |
| More scenarios that wait | UC-20 main, V1 and E4 wait for task #666 and for a world that makes a model current, while UC-06 E5 and the other flows of UC-05 and UC-20 have no world yet. |

## How a person's home reads what waits for her

`PendingReads` in `annotation/pending_reads.py` gives a person's home the work that Annotation's file holds for each of her roles ([UC-51](../use-cases/UC-51.md) main.2). The local API asks it over the file opened read-only ([D-1038](../decisions.md#technology-of-the-modules)), and [the Desktop shell's page](desktop-shell.md#what-waits-for-a-person-in-annotations-file) gives each item with its count.

For a batch and for a review batch, the home and the screen that the item opens agree on what is left, because both ask the same reads and rules. `StandingReads` in `annotation/standing_reads.py` reads where a sequence stands for its annotator, `read_open_work` reads the work she left open, and `OwnStanding.is_left` tells whether the sequence still waits for her. `left_for_her` does the same for a doubt of a review batch or of an escalation, once it knows whether she is the only active expert ([UC-16 E9](../use-cases/UC-16.md)), and `ConversationRows` reads the doubts and the messages. An escalation may arrive before the record of its field ([D-1091](../decisions.md#design-points-fixed-before-the-code)). `ReviewReads.held_rows` then leaves the field out, so the rest of her work still shows.

The coordinators' count of fields that need another expert reads the mark `needs_another_expert` that the consensus rule leaves on a row ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). The count differs from the review queue in the following two cases:

- **No entry in the queue.** A blank that is disputed while the organisation has no expert carries the mark without an entry, so the home counts the blank and the queue does not list it.
- **Held by an open review batch.** The queue shows the field as held by its batch. The home still counts it, because the field stays on the coordinators' list until another expert or a specialist answers it ([UC-19](../use-cases/UC-19.md) V4).

A message carries no mark of who read it. `ConversationRows.naming` therefore counts a message that names a person until she writes a later one about the same field of the sequence. The planner may reopen the rule ([D-1114](../decisions.md#how-the-coding-runs)).

Synchronisation and membership groups the acts that arrived too late, and Annotation alone knows the batch of an answer and why the answer does not count. `AnswerView.uncounted_answers` of the shared kernel therefore gives every answer that arrived and does not count, with both facts ([D-1038](../decisions.md#technology-of-the-modules)). The index `answer_by_not_counted_reason` holds these answers alone, so the read stays short as the answers grow. The reminder of reopened fields starts at the discarded answers through the same index (UC-06 V11).

## How the export screen reads who shows and which species

Two queries of [UC-11](../use-cases/UC-11.md) belong to Annotation: `count_media_showing_people` (E2.1) and `list_scope_species` (V1.1). `pacha.annotation.scope_reads` runs their two fixed statements over Annotation's own file. The second is the kernel's `FINAL_SPECIES`, which `AnswerView.species_at_final` runs too, so a survey and an export name the same species. Media's view gives the sequences and the media of the scope through `MediaReads` ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The enforcement point lets only a coordinator call them, so neither reads a role ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The code decides the following points:

| Point | What the code does |
|---|---|
| Who shows | A medium shows people when a track of kind person draws a box on it, whoever made the track: an answer and a proposal both count. The count asks Media which of those media lie in the scope, so a period that cuts a sequence apart counts only the media it keeps. |
| The mark not public | The count reads tracks and ignores the lift of a mark, since the contract's definition names the tracks alone. UC-11 says more: an answer that holds a person marks every medium of its sequence, and a proposal made before a lift does not count (V5, [D-966](../decisions.md#phase-2-requirements-september-to-november-2026)), so the planner may reconcile the contract with the use case ([D-1114](../decisions.md#how-the-coding-runs)). |
| Media that never leave | A medium in «Papelera» or erased puts no sequence in the scope and counts none ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026), [D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The species | A species counts once a species field of a sequence of the scope is Final on it, and each species comes once, in the alphabetical order of its scientific name, with the mark that its row holds. |
| New reads of Media's view | `MediaView.sequences_in_scope` and `count_in_scope` are built, and `DeploymentView.offsets_in_scope` gives the deployments of the scope with their clocks' offsets; a deployment or a survey that a coordinator deleted stays out ([D-390](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## What Annotation reads of the models

Annotation reads the models' settings through `ModelsView`, which opens the file of Models and datasets read-only, so no worker need run ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A change of a setting therefore writes nothing in Annotation. The following table gives what each act of Models and datasets changes here:

| Act | What Annotation does |
| --- | --- |
| `set_current_model`, `set_comparison_model` | The ranking and the «sin probar» mark read the models that hold each job. The count of automated labels reads both, and a comparison model can only block a label. |
| `set_detection_threshold` | On a sequence with no answer, the screens show the detected boxes at or above the new threshold. An answered sequence keeps the threshold of its first answer for the boxes that it held then (UC-26 V3.4). |
| `update_category_mappings` | A proposal already carries the value of the organisation, so a new mapping needs no reaction. |
| `accept_model`, `withdraw_category_automation` | The count reads each model's automated categories with their thresholds, without the withdrawn ones ([D-839](../decisions.md#phase-2-requirements-september-to-november-2026)). The accepted threshold of a category that stays a suggestion is not applied yet, so every suggestion shows whatever its probability (UC-25 V7.2 and V8, [D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| `doubt_model_label` | The entry of the doubt waits for no review batch, so the annotators are still asked the field and no answer changes ([D-943](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The record of a doubted model label is a `ReviewQueueEntry`, the type that `doubt_field` also writes. Its body names the field and `model_label`, the prediction that the expert doubted, and that key tells the two doubts apart. An entry of a model label keeps that prediction in `model_label` of `review_queue_entry` (an added column: the update rebuilds Annotation's file, S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Such an entry never waits, because a waiting entry would send the field to the experts and take it from the annotators ([D-692](../decisions.md#phase-2-requirements-september-to-november-2026)). A field that is already Final is not asked again. Three reads leave out each entry that names a label, so the doubt takes no work from the expert who raised it:

- the flagged mark of a row under review (UC-16 E2);
- the reason that a review batch shows for a field;
- the rule that keeps an animal in a review batch while no animal of its field entered the queue (UC-06 V5).

### Which boxes of the models a screen shows

The detector's stored result keeps every box down to a low score, and `hidden_boxes` in `shown_boxes.py` picks the boxes that a screen leaves out ([D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-965](../decisions.md#consensus-and-review)). A box that a model filled, or one with no score, meets no threshold. The following table gives the rule in each case:

| Box of a model | When a screen shows the box |
| --- | --- |
| Any box of another person's recompute | Never, whatever the score, but for the case of the expert's review told below. The recompute's proposals stay off the screens too, and `accept_proposals` takes none of them (UC-02 V16.2, [D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A detected box of the viewer's own recompute | At or above the threshold of that run ([D-835](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A detected box, on a sequence with no answer that counts | At or above the detector's threshold in force, 0.2 while no expert set one. |
| A detected box that an answered sequence held at its first answer | At or above the threshold in force when that answer arrived, or when the person gave a waiting one (UC-26 V3.4, [D-1091](../decisions.md#design-points-fixed-before-the-code)). The sequence held a box whose proposal arrived no later than that answer. |
| A detected box of a run after the first answer | At or above the threshold in force, since the detector may be new (UC-33 main, [D-247](../decisions.md#phase-2-requirements-september-to-november-2026), [D-836](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The rule serves the annotator's screens, the animal's preview, the expert's review, the blank sweep and the consultation of a sequence. An animal that loses every box this way leaves the answering screen with its proposals, and `accept_proposals` answers nothing on such an animal. The animal stays on the annotator's screen while an answer of the annotator names the animal. The consultation drops the boxes and the track of such an animal and keeps its proposals, since the contract gives each proposal on a field of the sequence. No threshold hides a box that a person placed.

The expert's review also drops an animal that loses every box, unless one of its doubtful fields names that animal. Such an animal keeps its track and every box, since the expert must see which animal the field asks about (UC-16 main.2). The review gives no proposal before the answer, so the recompute's proposals stay off it.

Two points are open:

- The progress of a batch still counts an animal that the annotators' screens hide, so a sequence whose shown animals are all Final stays incomplete. The rebuild of the tracks, which SM9 of [Models and datasets](models-and-datasets.md) leaves for a later task, should remove an animal that the threshold hides. The rebuild must keep an animal of a recompute that its annotator answered, because its field holds a counted vote.
- A box that an annotator places on an animal that her own recompute found (UC-02 V14.1) brings the animal to the other annotators. `get_next_sequence` gives them the animal with that box and `list_tracks` gives it with no box, while the recompute's boxes and proposals stay hidden (UC-02 V16.2).

### Which labels count at the level of models alone

`list_sequence_counts_by_level` counts a sequence when one of its fields holds a label by the following rules:

1. The proposal arrived, and its run finished with the organisation's usual settings, so no recompute counts ([D-370](../decisions.md#records-and-trust), [D-570](../decisions.md#phase-2-requirements-september-to-november-2026), [D-835](../decisions.md#phase-2-requirements-september-to-november-2026)).
2. Each model counts by its latest proposal, and a blank never counts ([D-939](../decisions.md#phase-2-requirements-september-to-november-2026)).
3. The probability reaches the threshold of a category that the model automated. A proposal with no probability reaches none ([D-316](../decisions.md#phase-2-requirements-september-to-november-2026), [D-837](../decisions.md#phase-2-requirements-september-to-november-2026)).
4. Every current or comparison model that automated a labelled value labels exactly the labelled values (UC-21 V12.1).
5. A current model is among the models that agree, since the contract counts what the current model automated.

`agreed_labels` in the shared kernel holds rules 2 to 4, and Publication labels its export with the same function. Neither module may import the other ([C14 of D-1066](../decisions.md#rules-of-the-code)).

## How a query travels

A query reads the module's read models and changes nothing. The following steps follow `get_open_assignment` (UC-01):

1. The local API calls `get_open_assignment(holder, kind)`.
2. `Annotation` selects the assignments of the holder that are Issued or Being worked.
3. The assignment asks its batch for the code and the sequence counts, and asks `MediaView` for the total size of the batch's media.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant A as Annotation
    participant S as BatchAssignment
    participant B as Batch
    participant M as MediaView
    API->>A: 1 get_open_assignment(holder, kind)
    A->>A: 2 find_open_assignments(holder, kind)
    A->>S: 3 summarise(holder)
    S->>B: 3.1 get_code(), count_sequences(), count_sequences_left(holder)
    S->>M: 3.4 total_size(batch)
    A-->>API: AssignmentSummary
```

## Operations by use case

The module has 231 operations: 74 commands and 157 queries, 132 of them in BC1a and 99 in BC1b. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries | Commands named |
|---|---|---|---|---|
| UC-01 Take a batch | 7 | 1 | 6 | `take_batch` |
| UC-02 Annotate sequence | 33 | 14 | 19 | `accept_proposals`, `clear_proposals`, `close_guide` and 11 more |
| UC-05 Hand back a batch | 6 | 2 | 4 | `hand_back_assignment`, `hand_back_overdue_assignments` |
| UC-06 Partition sequences into batches | 25 | 8 | 17 | `abandon_partition`, `accept_partition`, `cancel_batch` and 5 more |
| UC-07 Assign batch | 24 | 8 | 16 | `assign_batch`, `cancel_assignment`, `discard_assignment_answers` and 5 more |
| UC-09 Measure inter-observer agreement | 4 | 1 | 3 | `open_field_disagreements` |
| UC-11 Export the dataset | 4 | 1 | 3 | `lift_not_public_mark` |
| UC-16 Review sequence | 18 | 5 | 13 | `end_batch`, `escalate_fields`, `keep_partial_work` and 2 more |
| UC-18 Correct a final record | 6 | 1 | 5 | `record_answer` |
| UC-19 Escalate a sequence | 8 | 3 | 5 | `escalate_fields`, `give_back_field`, `hand_back_overdue_assignments` |
| UC-20 Prioritise sequences for annotation | 5 | 1 | 4 | `release_prioritised_set` |
| UC-21 Analyse observations | 2 | 1 | 1 | `doubt_field` |
| UC-28 Import an external model | 2 | 0 | 2 | none |
| UC-33 Run inference | 1 | 0 | 1 | none |
| UC-34 Trigger retraining | 1 | 0 | 1 | none |
| UC-36 Manage people | 3 | 1 | 2 | `exclude_person_answers` |
| UC-37 Configure the consensus rule | 9 | 2 | 7 | `reject_threat_category_proposal`, `update_consensus_rule` |
| UC-42 Report on assignments | 2 | 0 | 2 | none |
| UC-43 Manage observation fields | 24 | 11 | 13 | `add_field_values`, `change_field_readers`, `create_observation_field` and 8 more |
| UC-45 Converse on a sequence | 14 | 4 | 10 | `erase_message_text`, `open_field_messages`, `open_reply` and 1 more |
| UC-47 Calibrate the consensus rule | 17 | 7 | 10 | `accept_calibration`, `decline_calibration`, `open_field_answers` and 4 more |
| UC-48 Identify an individual | 12 | 3 | 9 | `escalate_fields`, `record_individual_answer`, `set_aside_field` |
| UC-49 Manage the catalogue of individuals | 18 | 7 | 11 | `create_characteristic`, `create_individual`, `delete_individual` and 4 more |
| UC-51 Consult pending work | 1 | 0 | 1 | none |
| UC-52 Consult sequences | 9 | 2 | 7 | `open_field_answers`, `open_sequence_answers` |

Use case UC-02 holds 33 operations, UC-06 holds 25, and UC-07 and UC-43 hold 24 each.
