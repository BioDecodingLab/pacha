# Annotation design: answers are records and the consensus rule derives the state

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Annotation, module BC1, hands out batches of sequences, records the answers of annotators and experts, and derives the state of each field with the consensus rule. The module is an event-sourced domain model with CQRS: every answer is a record, and SQLite read models answer the queries ([D-1050](../decisions.md#technology-of-the-modules)). The consensus vote is a Rust loop, so each rule exists once ([D-1046](../decisions.md#technology-of-the-modules)), and it adds whole millionths of a point, so every computer reaches the same total ([D-1044](../decisions.md#technology-of-the-modules)). The design has two files, BC1a and BC1b, because of the module's size, and this page merges them. The page holds 80 design classes, the services and stores, the path of one command and one query, and 226 operations by use case. [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) makes a saved record the event, and [D-1085](../decisions.md#design-points-fixed-before-the-code) and [D-1095](../decisions.md#design-points-fixed-before-the-code) make every computer draw the same random check. [D-1098](../decisions.md#design-points-fixed-before-the-code) gives Annotation's subscriber the default rule and fields of a new organisation.

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers. |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | `get_open_assignment` reads SQLite rows that the record files rebuild ([D-265](../decisions.md#records-and-trust)). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | A batch assignment creates its own answers, and the service only delegates. |
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it. | `record_sequence_answers` writes an `Answer` record for each field answered. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Annotation reads the size of a batch's media through `MediaView` ([D-1038](../decisions.md#technology-of-the-modules)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | Each command ends with `RecordOutbox.append`. |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `AnnotationSubscriber` keeps the checkpoint, so a record seen twice changes nothing ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| sequence | The media of one deployment taken close together; the unit that people annotate. | A sequence of three photos has one species field, one count field and so on. |
| annotation batch | A set of whole sequences that a coordinator prepares for one or more annotators, with the fields it asks. | `take_batch` gives a batch to an annotator. |
| assignment | A piece of work given to one person: a batch to work, or the fields of a sequence an expert escalates. The assignment is the thing that closes. | `hand_back_assignment` closes an assignment that its holder cannot finish. |
| answer | What one person records for one observation field of a sequence. The consensus rule counts it, and other voters cannot see it until the field is Final. | An annotator answers «species» with a value, or with «unknown». |
| proposal | An observation that a model made and that no human has yet dispositioned. | `accept_proposals` turns the proposals of a sequence into answers. |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree. | A rule version signed by a coordinator applies to every field of every computer. |
| review queue | The pool of doubtful fields: flagged, disputed, drawn for the audit or the random check, and individuals to confirm. | `doubt_field` puts a field in the queue (A104). |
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
| Random check | Each computer hashes the sequence's identifier, the rule version in force when its last field became Final, and the arrival stamp of that record, and compares the result with the share. No record is stored for the draw. | [D-1085](../decisions.md#design-points-fixed-before-the-code), [D-1092](../decisions.md#design-points-fixed-before-the-code), [D-1095](../decisions.md#design-points-fixed-before-the-code) |
| `RecordOutbox` and `CloudStamp` | Owned by BC2; each command appends its records in one call. | strike S9, [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `LocalWorkStore` | Keeps the unsaved work of this computer when a sequence goes to repair. | [D-1063](../decisions.md#rules-of-the-code) |
| `AnnotationSubscriber` | Handles 44 reactions of the contracts: it writes the default consensus rule and fields of a new organisation from its founding record, applies each verified record in stamped order, puts a doubted model label in the annotators' check, and reads the changed cameras, stations and new sequences through views. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1098](../decisions.md#design-points-fixed-before-the-code) |

[D-1098](../decisions.md#design-points-fixed-before-the-code) gives the subscriber the links A113 and A186, which tie the default rule and each default field to the organisation, because each module gives identifiers only to its own records ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## How a command travels

A command enters through the local API, which calls `Annotation`. The service checks the state the guards need, then delegates to the domain classes, which create the records, and it appends each record to the outbox. The following steps follow `record_sequence_answers` (UC-02):

1. The local API calls `record_sequence_answers(annotator, assignment, sequence, answer)`.
2. `Annotation` finds the assignment and asks it whether it is open, whether it holds the sequence, and whether the answer covers every asked field.
3. `Annotation` finds the field of the sequence.
4. The assignment reads the clock and creates the `Answer` along A85, and the service appends the answer.
5. When the annotator marks a behaviour span, a not-public mark or a doubt, the answer or the field creates it, and the service appends it.
6. The assignment records that it was opened, and the service appends that record.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant A as Annotation
    participant S as BatchAssignment
    participant F as FieldOfASequence
    participant N as Answer
    participant O as RecordOutbox
    API->>A: 1 record_sequence_answers(annotator, assignment, sequence, answer)
    A->>S: 3-5 is_open(), holds_sequence(), asks_every_field_of()
    A->>F: 7 find_field_of(sequence, field)
    A->>S: 8 answer_field(annotator, field, answer)
    S->>N: 8.2 create(field, classified_by, assignment, answer)
    A->>O: 9 append(answer)
    A->>N: 10, 12 mark_behaviour(), mark_not_public()
    A->>F: 14 write_doubt()
    A->>S: 16 open()
    A->>O: 17 append(opened assignment)
```

The reactions of other modules start from the record ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Media notes that the sequence has an answer, so its card no longer regroups.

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

The module has 226 operations: 72 commands and 154 queries, 129 of them in BC1a and 97 in BC1b. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries | Commands named |
|---|---|---|---|---|
| UC-01 Take a batch | 7 | 1 | 6 | `take_batch` |
| UC-02 Annotate sequence | 31 | 13 | 18 | `accept_proposals`, `clear_proposals`, `close_guide` and 10 more |
| UC-05 Hand back a batch | 5 | 2 | 3 | `hand_back_assignment`, `hand_back_overdue_assignments` |
| UC-06 Partition sequences into batches | 24 | 8 | 16 | `abandon_partition`, `accept_partition`, `cancel_batch` and 5 more |
| UC-07 Assign batch | 24 | 8 | 16 | `assign_batch`, `cancel_assignment`, `discard_assignment_answers` and 5 more |
| UC-09 Measure inter-observer agreement | 4 | 1 | 3 | `open_field_disagreements` |
| UC-11 Export the dataset | 4 | 1 | 3 | `lift_not_public_mark` |
| UC-16 Review sequence | 17 | 4 | 13 | `end_batch`, `escalate_fields`, `record_answer` and 1 more |
| UC-18 Correct a final record | 6 | 1 | 5 | `record_answer` |
| UC-19 Escalate a sequence | 8 | 3 | 5 | `escalate_fields`, `give_back_field`, `hand_back_overdue_assignments` |
| UC-20 Prioritise sequences for annotation | 5 | 1 | 4 | `release_prioritised_set` |
| UC-21 Analyse observations | 2 | 1 | 1 | `doubt_field` |
| UC-33 Run inference | 1 | 0 | 1 | none |
| UC-34 Trigger retraining | 1 | 0 | 1 | none |
| UC-36 Manage people | 3 | 1 | 2 | `exclude_person_answers` |
| UC-37 Configure the consensus rule | 9 | 2 | 7 | `reject_threat_category_proposal`, `update_consensus_rule` |
| UC-42 Report on assignments | 2 | 0 | 2 | none |
| UC-43 Manage observation fields | 24 | 11 | 13 | `add_field_values`, `change_field_readers`, `create_observation_field` and 8 more |
| UC-45 Converse on a sequence | 13 | 4 | 9 | `erase_message_text`, `open_field_messages`, `open_reply` and 1 more |
| UC-47 Calibrate the consensus rule | 17 | 7 | 10 | `accept_calibration`, `decline_calibration`, `open_field_answers` and 4 more |
| UC-48 Identify an individual | 11 | 3 | 8 | `escalate_fields`, `record_individual_answer`, `set_aside_field` |
| UC-49 Manage the catalogue of individuals | 18 | 7 | 11 | `create_characteristic`, `create_individual`, `delete_individual` and 4 more |
| UC-51 Consult pending work | 1 | 0 | 1 | none |
| UC-52 Consult sequences | 9 | 2 | 7 | `open_field_answers`, `open_sequence_answers` |

Use case UC-02 holds 31 operations, and UC-06, UC-07 and UC-43 hold 24 each.
