<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Media (BC5)

## Overview

This page holds the eight concepts of Media (BC5), its rules and one entry for each of its 11 pairs. The module brings each card's photos and videos into the store, fingerprints them and groups them into sequences. The module keeps them safe through verified backups and frees local space without losing a file. The module is an active record behind a service layer, and maps its rows with Peewee, as the Field register does ([D-1050](../decisions.md#technology-of-the-modules), [D-1087](../decisions.md#design-points-fixed-before-the-code)). Rust computes the digests of the media files, so the rule exists once ([D-1046](../decisions.md#technology-of-the-modules)).

PACHA fingerprints each medium with SHA-256 at import and compares it with the provider's hash after upload ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). Media reacts to the Field register's record of a reference distance and writes the distance into its own file ([D-1088](../decisions.md#design-points-fixed-before-the-code), [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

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
| state machine | The states that an object passes through and the events that move it from one state to another. | A camera moves from Registered to Deployed when its deployment is saved (UC-13). |
| enumeration | A type whose values form a closed list. | DeploymentState holds the four states of a deployment: Active, Ended, Ingested and Archived. |
| primitive | A value built from several parts under a rule of its own, used as the type of an attribute. | Position is a primitive: a latitude and a longitude in WGS84 decimal degrees. |
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple. | Media keeps cards, media and sequences as active records, and a medium from a card carries 24 attributes. |
| layered architecture | An architecture that stacks the code in layers, such as presentation, business logic and data access, each layer calling only the one below it. | The Field register puts a service layer between its screens and its active records, and the Desktop shell uses three layers. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| media | One image or video file. | Photo 0437 of a card is one medium. |
| sequence | The media of one deployment taken close together, grouped at import by the grouping interval. People annotate one sequence at a time. | By default a new sequence starts once 30 seconds pass after the end of the previous firing ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| grouping interval | The gap between two firings of one deployment below which import groups them into one sequence. The coordinator defines it, 30 seconds by default ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)). | Two firings 20 seconds apart fall into one sequence. |
| lost medium | A medium whose file is damaged or missing with no copy left anywhere. Its record and metadata stay. | A file that a failing card corrupted, with no backup, is a lost medium ([D-302](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| backup place | A disk or a cloud account that the organisation owns, which PACHA accepts as a place for backups, with the coordinator who keeps it ([D-862](../decisions.md#phase-2-requirements-september-to-november-2026)). | An external disk kept by one coordinator is a backup place. |
| recycle bin | Where a coordinator sends a file, a card or a deployment's media, with her reason, before they are erased. Files wait there 30 days, restorable ([D-968](../decisions.md#phase-2-requirements-september-to-november-2026)). | A medium sent to the bin on 1 June is restorable until 1 July. |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](../decisions.md#technology-of-the-modules)). |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid with its aggregates as units, Media's a diamond of integration tests over real folders, and those of Publication and analysis a reversed pyramid that exports a package and validates it (QA-7). |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes to the record files and answers queries from SQLite read models rebuilt from them ([D-265](../decisions.md#records-and-trust), [D-1050](../decisions.md#technology-of-the-modules)). |
| derived association | An association that PACHA computes from links it already holds and never records. Its pair entry gives its kind and its rule. | A batch's /survey is the one survey that holds every sequence of the batch, or none (A109). |
| abstract class | A class with no object of its own, because each of its objects belongs to a specific class. | Observation is abstract: each observation is an answer or a proposal (G8). |
| Peewee | A Python library that maps each row of a SQLite table to an object, the mapper of an active record. | The Field register and Media load and save their rows with Peewee ([D-1087](../decisions.md#design-points-fixed-before-the-code)). |

## What the module is

The following table gives the module's type and the patterns for its logic, architecture and tests, which Learning Domain-Driven Design, Ch. 10, picks for it:

| Property | Value |
| --- | --- |
| Type | supporting module |
| Business logic | Active record |
| Architecture | Layered architecture with an application (service) layer, and CQRS for its two stores |
| Tests | Testing diamond |
| Concepts in the model | 8 |
| Pairs reviewed here | 11 |

The module reads the data of other modules only through read-only views in the shared kernel, and the import checker refuses any other read ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what it reads:

| Module | Concepts read |
| --- | --- |
| BC4 Field register | Deployment, Visit, Station, Camera, Survey |
| BC2 Synchronisation and membership | Person, Organisation |
| BC1 Annotation | Assignment, BatchAssignment, FieldOfASequence, Observation, Batch, Track, Message, ObservationField, PrioritisedSet |
| BC3 Models and datasets | InferenceRun, DatasetVersion, Model, Evaluation |

## Concepts

The following tables list the 8 concepts of the module by area of the model. Kind says whether a concept is independent, which makes sense alone, or dependent, which needs a partner named when it is created. Abstract marks a class with no object of its own:

### Media and sequences

| Concept | Kind | What it is |
| --- | --- | --- |
| Card (C36) | dependent | One stay of a memory card in a camera, from the visit that put it in to the visit that took it out, imported into one deployment, such as RIV03_R1. |
| CardFailure (C119) | dependent | The record that one card was lost or cannot be read, with the reason. |
| Media (C5) | dependent, abstract | One image or video file PACHA keeps: a medium from a card, or a photo an expert brings from outside PACHA. |
| CardMedium (C110) | dependent | One image or video file a camera wrote, imported from its card, such as photo 0437 of RIV03_R1. Later decision [D-1088](../decisions.md#design-points-fixed-before-the-code): the Field register records the known distance at which a photo of a deployment was taken, and Media reacts to that record and writes the distance into its own file. |
| BroughtPhoto (C111) | dependent | A photo an expert brings from outside PACHA as a reference photo, kept without its metadata, its GPS position included. |
| Sequence (C6) | dependent | One firing of the camera: the burst of media it produced, grouped by the grouping interval, such as RIV03_R1-0437. |
| BackupPlace (C39) | independent | A disk or a cloud account the organisation owns, accepted as a place for backups and kept by one coordinator. |
| VerifiedCopy (C40) | dependent | One medium's copy on one backup place, checked against the medium's fingerprint. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| Card | label | String, 1 | - |
| Card | groupingInterval | Duration, 0..1 | - |
| Card | importedAt | DateTime, 0..1 | Derived: When its last medium was imported; the computer that records it groups the sequences ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)). Empty for a lost or unreadable card. |
| Card | period | `Interval<DateTime>`, 1 | Derived: From the visit that put it in to the visit that took it out. |
| Card | timesConfirmed | Boolean, 1 | Derived: True when no visit of its period has a clock that disagrees, or once the clock correction of Import media (UC-14 E4) corrected its media; its later photos then count. |
| Card | awaitsAnswer | Boolean, 1 | Derived: True while a medium of the card lies outside its deployment's period or carries the serial of another camera, unless its time is marked unrecoverable (UC-14 E2, E4, E7); its sequences enter no batch meanwhile ([D-684](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Card | backedUp | Boolean, 1 | Derived: True when every medium of the card has a verified copy on a place not lost. |
| CardFailure | kind | CardProblem, 1 | - |
| CardFailure | reason | String, 1 | - |
| Media | kind | MediaKind, 1 | - |
| Media | fingerprint | Fingerprint, 1 | Unique. |
| Media | sizeBytes | Integer, 1 | - |
| Media | importedAt | DateTime, 1 | - |
| Media | fileState | FileState, 1 | Initial value unverified. |
| Media | fileStateReason | String, 0..1 | - |
| Media | fileStateSince | DateTime, 0..1 | - |
| Media | filePublic | Boolean, 1 | Derived: False while a not-public mark on it is not lifted (Camtrap DP filePublic). |
| CardMedium | fileName | String, 1 | - |
| CardMedium | captureMethod | CaptureMethod, 1 | - |
| CardMedium | cameraTimestamp | DateTime, 1 | - |
| CardMedium | timestamp | DateTime, 1 | - |
| CardMedium | timeConfirmed | Boolean, 1 | Initial value false. |
| CardMedium | timeUnrecoverable | Boolean, 1 | Initial value false. |
| CardMedium | carriesGps | Boolean, 1 | - |
| CardMedium | sharedCopyFingerprint | Fingerprint, 0..1 | - |
| CardMedium | markedCameraSetup | Boolean, 1 | Initial value false. |
| CardMedium | cameraMake | String, 0..1 | The make that its file names, as the file writes it, such as BUSHNELL. The planner added it on 21 November 2026 under [D-1114](../decisions.md#how-the-coding-runs), so the Field register can propose a camera's make and warn when it differs (UC-12 V6, E7). |
| CardMedium | cameraModel | String, 0..1 | The model that its file names, as the file writes it, added with cameraMake. |
| CardMedium | cameraSerialNumber | String, 0..1 | - |
| CardMedium | duration | Duration, 0..1 | - |
| CardMedium | referenceDistanceMetres | Real, 0..1 | - |
| CardMedium | isNight | Boolean, 0..1 | Derived: From its timestamp and its station's generalised position and height band, the same figure for every role; empty when its time is unrecoverable, since it counts as neither day nor night. |
| CardMedium | analysisUse | AnalysisUse, 1 | Derived: Full; species seen only for unrecoverable time; none in the recycle bin or erased. |
| Sequence | capturedAt | DateTime, 1 | Derived: The timestamp of its first medium. |
| Sequence | withdrawn | Boolean, 1 | Initial value false. |
| Sequence | incomplete | Boolean, 1 | Derived: True when a medium of the sequence is lost and the sequence is annotated from the media left ([D-302](../decisions.md#phase-2-requirements-september-to-november-2026), [D-537](../decisions.md#phase-2-requirements-september-to-november-2026)). The attribute is not the opposite of complete, which says that every field its batch asks is Final. |
| Sequence | inRepair | Boolean, 1 | Derived: True while one of its media is unreadable; nobody answers from it. |
| Sequence | complete | Boolean, 1 | Derived: True when every field its open annotation batch asks is Final, with a value, as not visible or, by the experts' agreement, as unknown. |
| Sequence | confidence | Real, 0..1 | Derived: From the current models' proposals; 1 minus the detector's best score where the model found nothing; empty while the current model has not run on the sequence. |
| Sequence | isNight | Boolean, 1 | Derived: True when most of its media that count as day or night are night media. |
| Sequence | disagreesWithComparisonModel | Boolean, 1 | Derived: True when the comparison model names another species than the current one. |
| BackupPlace | name | String, 1 | Unique. |
| BackupPlace | kind | BackupPlaceKind, 1 | - |
| BackupPlace | lost | Boolean, 1 | Initial value false. |
| BackupPlace | lastRunAt | DateTime, 0..1 | - |
| VerifiedCopy | verifiedAt | DateTime, 1 | - |
| VerifiedCopy | countsAsVerified | Boolean, 1 | Derived: False once its backup place is recorded lost; a card is backed up only while each of its media has a copy that counts as verified (UC-15 V6). |

## Kept outside the conceptual model

The module also keeps the following items, which the model leaves out:

| Item | Why the model leaves it out |
| --- | --- |
| Folder mapping, Folder name pattern | S11: Communication with other systems and the passing state of an import, such as the pattern of folder names. |
| Backup run, Backup password | S15: Backup runs and their passwords are storage. BackupPlace and VerifiedCopy keep what the use cases read back ([D-972](../decisions.md#phase-2-requirements-september-to-november-2026), [D-864](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## Rules

The module guards the following rules:

- The media keep the organisation's folder layout, one folder per card retrieval with the files as the camera named them (TC-11, [D-227](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Media are grouped into sequences by the grouping interval, counted from the end of the previous firing, and the card records the value used ([D-260](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Every medium is fingerprinted with SHA-256 at import, and with QuickXorHash for OneDrive, and compared with the provider's hash after upload ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A lost or unreadable card holds no media ([D-668](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Shared media carry no GPS metadata; originals with GPS stay in the coordinators' folder ([D-354](../decisions.md#privacy-and-storage), QA-0).
- A backup copies photos and shared record files as they are and locks the coordinators' part with a password ([D-861](../decisions.md#phase-2-requirements-september-to-november-2026)).
- An import keeps every file it finished when it stops, and a repeated import adds only new files (IFR-1, QA-9).

The concepts carry the following invariants:

- I-10, Card: A card with a failure holds no media ([D-668](../decisions.md#phase-2-requirements-september-to-november-2026): A lost or unreadable card's nights are worked without data and leave the effort; only that card's period does).
- I-84, Card: A card and the visit that took it out belong to the same deployment ([D-683](../decisions.md#phase-2-requirements-september-to-november-2026): A card attaches to the first visit after its first photo that took a card out; the camera serial breaks ties).
- I-85, Sequence: The media of a sequence come from one card.

### States and transitions

The following table lists the concepts whose state changes, with the transitions and how PACHA keeps each state, citing the section of Object-Oriented Analysis and Design for Information Systems that applies:

| Concept | State attribute | States | Transitions | How the state is kept |
| --- | --- | --- | --- | --- |
| Media | fileState | available, unverified, unreadable, lost, in the recycle bin, erased, retained | unverified -> available: the store's hash matches the fingerprint; available -> unreadable: the file will not open, even fetched again; unreadable -> available: restored from a verified copy; unreadable -> lost: no copy is left anywhere; available -> in the recycle bin: a coordinator sends it; in the recycle bin -> available: restored within the days allowed; in the recycle bin -> erased: the days end or a coordinator empties the recycle bin, «Papelera»; available -> erased: «Borrar el archivo»; available -> retained: «retener» moves the file to the coordinators | Stable transition (§9.3.1): one state attribute, the record keeps its structure. |

### Enumerations

The following table lists the closed lists of values that the concepts use:

| Enumeration | Values | Decision |
| --- | --- | --- |
| CardProblem | lost, unreadable | [D-668](../decisions.md#phase-2-requirements-september-to-november-2026): A lost or unreadable card's nights are worked without data and leave the effort; only that card's period does |
| MediaKind | still, clip | Dictionary rows still and clip. |
| CaptureMethod | activityDetection, timeLapse | [D-680](../decisions.md#phase-2-requirements-september-to-november-2026): Each time-lapse photo is a sequence of its own, never joined with others. Camtrap DP values. |
| AnalysisUse | full, species seen only, none | [D-981](../decisions.md#phase-2-requirements-september-to-november-2026): Nights a clock failure leaves unrebuildable stay out of the effort, marked 'hora no recuperable'; their media count for species seen; [D-1009](../decisions.md#phase-2-requirements-september-to-november-2026): Media in 'Papelera' or marked 'borrado' stop counting in analyses; a card's nights there leave the trap-nights |
| BackupPlaceKind | disk, cloud account | [D-862](../decisions.md#phase-2-requirements-september-to-november-2026): A backup place is a disk or cloud account the organisation owns, recorded with the coordinator who keeps it |

### Primitives

The following table lists the values built from several parts:

| Primitive | Structure | Rule |
| --- | --- | --- |
| Fingerprint | String of 64 hexadecimal characters | The SHA-256 hash of the bytes it identifies ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## Pairs

The following 11 entries give one pair each, the riskiest first ([D-1032](../decisions.md#the-model-and-how-it-is-reviewed)). A pair whose concepts sit in two modules appears in the module that needs the pair most, and the other module lists it at the end of its page.

### P132: Media and Person (A27)

```mermaid
classDiagram
    class Media {
        <<abstract>>
    }
    Media "media *" -- "importedBy 1" Person
```

- Reading: A medium is imported, or brought, by one person. A person has imported many media.
- Decisions:
  - [D-197](../decisions.md#phase-2-requirements-september-to-november-2026): Media import and recognition import are not concepts; who transferred a file and when are attributes of Media.
  - [D-207](../decisions.md#phase-2-requirements-september-to-november-2026): Annotator becomes Person; associations record who assigned, who trained, who imported and who accepted.

### P142: Person and BackupPlace (A63)

```mermaid
classDiagram
    Person "keeper 1" -- "placesKept *" BackupPlace
```

- Reading: A coordinator keeps many backup places. A backup place is kept by one coordinator.
- Decisions:
  - [D-862](../decisions.md#phase-2-requirements-september-to-november-2026): A backup place is a disk or cloud account the organisation owns, recorded with the coordinator who keeps it.

### P224: Organisation and BackupPlace (A185)

```mermaid
classDiagram
    Organisation "organisation 1" -- "backupPlaces *" BackupPlace
```

- Reading: An organisation has many backup places. Each backup place belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-862](../decisions.md#phase-2-requirements-september-to-november-2026): A backup place is a disk or cloud account the organisation owns, recorded with the coordinator who keeps it.

### P126: Card and Sequence (A112)

```mermaid
classDiagram
    Card "card 1" -- "sequences *" Sequence
```

- Reading: A card holds many sequences. A sequence comes from the card of its media.
- Derivation: `self.media.card`
- Kind: derived association.

### P131: Deployment and CardMedium (A4)

```mermaid
classDiagram
    Deployment "deployment 1" -- "media *" CardMedium
```

- Reading: A deployment has many card media. A card medium belongs to one deployment; a move to another deployment is a recorded act.
- Decisions:
  - [D-912](../decisions.md#phase-2-requirements-september-to-november-2026): A card moves with its media when all move to another deployment; a camera gains an optional serial number.
  - [D-681](../decisions.md#phase-2-requirements-september-to-november-2026): Moved media take their answered sequences whole; a version holding them keeps them as they were.

### P133: Deployment and Card (A54)

```mermaid
classDiagram
    Deployment "deployment 1" -- "cards *" Card
```

- Reading: A deployment has many cards. A card belongs to one deployment; it moves with its media when all of them move.
- Decisions:
  - [D-912](../decisions.md#phase-2-requirements-september-to-november-2026): A card moves with its media when all move to another deployment; a camera gains an optional serial number.
  - [D-679](../decisions.md#phase-2-requirements-september-to-november-2026): A card from a revision leaves its deployment Active; one from a retrieval makes the ended deployment Ingested.

### P125: Media and BackupPlace (A64)

```mermaid
classDiagram
    class Media {
        <<abstract>>
    }
    Media "media *" -- "backupPlaces *" BackupPlace : VerifiedCopy (association class)
```

- Reading: A medium has verified copies on many places. A place holds verified copies of many media.
- Kind: association class VerifiedCopy.
- Decisions:
  - [D-863](../decisions.md#phase-2-requirements-september-to-november-2026): A card can be backed up once imported; a deployment becomes Archived when its last card is backed up.
  - [D-913](../decisions.md#phase-2-requirements-september-to-november-2026): A backup place can be recorded lost; its copies stop counting as verified; deployments without one return to Ingested.
  - [D-864](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator restores from a backup one deployment's media or everything; each file is checked against its fingerprint.

### P123: Sequence and CardMedium (A5)

```mermaid
classDiagram
    Sequence "sequence 1" -- "media 1..*" CardMedium
```

- Reading: A sequence has one or more card media. A card medium belongs to one sequence.
- Decisions:
  - [D-072](../decisions.md#phase-11-the-business-model-august-to-september-2026): Disposition is at the sequence level; nothing is discarded.
  - [D-680](../decisions.md#phase-2-requirements-september-to-november-2026): Each time-lapse photo is a sequence of its own, never joined with others.

### P124: Card and CardMedium (A55)

```mermaid
classDiagram
    Card "card 1" -- "media *" CardMedium
```

- Reading: A card holds many card media, or none when lost or unreadable. A card medium comes from one card.
- Decisions:
  - [D-912](../decisions.md#phase-2-requirements-september-to-november-2026): A card moves with its media when all move to another deployment; a camera gains an optional serial number.
  - [D-863](../decisions.md#phase-2-requirements-september-to-november-2026): A card can be backed up once imported; a deployment becomes Archived when its last card is backed up.

### P259: Card and CardFailure (A256)

```mermaid
classDiagram
    Card "card 1" -- "failure 0..1" CardFailure
```

- Reading: A card has one failure, or none. A failure is of one card.
- Decisions:
  - [D-668](../decisions.md#phase-2-requirements-september-to-november-2026): A lost or unreadable card's nights are worked without data and leave the effort; only that card's period does.

### P263: Media over CardMedium, BroughtPhoto (G11)

```mermaid
classDiagram
    class Media {
        <<abstract>>
    }
    Media <|-- CardMedium
    Media <|-- BroughtPhoto
```

- Kind: generalisation, complete and disjoint.
- Reason: Both are files PACHA keeps, with a fingerprint, a state, not-public marks and copies; only a medium from a card has a card, a deployment, a sequence and the camera's facts; a file never changes kind.
- Decisions:
  - [D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49).

## Pairs reviewed in another module

The following table lists the pairs that reach this module and appear on another page:

| Pair | Concepts | Reviewed in |
| --- | --- | --- |
| P233 | CardMedium - Answer (A230) | [Annotation](annotation.md#p233-cardmedium-and-answer-a230) |
| P158 | CardMedium - Message (A101) | [Annotation](annotation.md#p158-cardmedium-and-message-a101) |
| P151 | AnnotationBatch - Sequence (A6) | [Annotation](annotation.md#p151-annotationbatch-and-sequence-a6) |
| P160 | PrioritisedSet - Sequence (A106) | [Annotation](annotation.md#p160-prioritisedset-and-sequence-a106) |
| P137 | Sequence - Track (A58) | [Annotation](annotation.md#p137-sequence-and-track-a58) |
| P138 | BoundingBox - CardMedium (A14) | [Annotation](annotation.md#p138-boundingbox-and-cardmedium-a14) |
| P145 | Media - ReferencePhoto (A76) | [Annotation](annotation.md#p145-media-and-referencephoto-a76) |
| P148 | Sequence - FieldOfASequence (A81) | [Annotation](annotation.md#p148-sequence-and-fieldofasequence-a81) |
| P139 | Media - NotPublicMark (A60) | [Annotation](annotation.md#p139-media-and-notpublicmark-a60) |
| P154 | Sequence - Message (A96) | [Annotation](annotation.md#p154-sequence-and-message-a96) |
| P147 | Sequence - Observation (A12) | [Annotation](annotation.md#p147-sequence-and-observation-a12) |
| P164 | BatchAssignment - Sequence (A111) | [Annotation](annotation.md#p164-batchassignment-and-sequence-a111) |
| P235 | Sequence - BatchMembership (A232) | [Annotation](annotation.md#p235-sequence-and-batchmembership-a232) |
| P134 | Card - Person (A195) | [Synchronisation and membership](synchronisation-and-membership.md#p134-card-and-person-a195) |
| P213 | DatasetVersion - CardMedium (A172) | [Models and datasets](models-and-datasets.md#p213-datasetversion-and-cardmedium-a172) |
| P190 | CardMedium - BoxPrediction (A148) | [Models and datasets](models-and-datasets.md#p190-cardmedium-and-boxprediction-a148) |
| P185 | InferenceRun - Card (A139) | [Models and datasets](models-and-datasets.md#p185-inferencerun-and-card-a139) |
| P186 | InferenceRun - Sequence (A140) | [Models and datasets](models-and-datasets.md#p186-inferencerun-and-sequence-a140) |
| P249 | DatasetVersion - CardMedium (A246) | [Models and datasets](models-and-datasets.md#p249-datasetversion-and-cardmedium-a246) |
| P135 | Visit - Card (A56) | [Field register](field-register.md#p135-visit-and-card-a56) |
| P136 | Visit - Card (A57) | [Field register](field-register.md#p136-visit-and-card-a57) |
| P129 | CardMedium - ControlPhoto (A50) | [Field register](field-register.md#p129-cardmedium-and-controlphoto-a50) |
| P258 | MemoryCard - Card (A255) | [Field register](field-register.md#p258-memorycard-and-card-a255) |
