<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Synchronisation and membership (BC2)

## Overview

This page holds the three concepts of Synchronisation and membership (BC2), its rules and its six pairs. The module lets every member's computer write the organisation's one store in its own cloud folders, with no server. The module signs, stamps, sends and receives record files, and judges each record on arrival against its author's access, roles and key at the stamped time ([D-370](../decisions.md#records-and-trust)). The module also keeps who belongs to the organisation and is the one point where a role is enforced ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The module is an event-sourced domain model with CQRS and an anticorruption layer around the storage provider, because the record files are a signed audit log from which a person's roles at a moment are folded ([D-1050](../decisions.md#technology-of-the-modules)). Rust checks each record file, so the rule exists once ([D-1046](../decisions.md#technology-of-the-modules)).

Records, record files, notary stamps and keys are storage and communication, so the conceptual model leaves them out (S9, S10). A person's organisations stay apart on her computer, and a computer makes one key for each organisation, so no key links them ([D-776](../decisions.md#phase-2-requirements-september-to-november-2026), [D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). The Organisation no longer keeps its two lists of identifiers: Annotation keeps their links, A113 and A186 ([D-1098](../decisions.md#design-points-fixed-before-the-code)).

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
| state machine | The states that an object passes through and the events that move it from one state to another. | A camera moves from Registered to Deployed when its deployment is saved (UC-13). |
| enumeration | A type whose values form a closed list. | DeploymentState holds the four states of a deployment: Active, Ended, Ingested and Archived. |
| primitive | A value built from several parts under a rule of its own, used as the type of an attribute. | Position is a primitive: a latitude and a longitude in WGS84 decimal degrees. |
| record | A signed entry that states one act and never changes. A change is a newer record that supersedes it ([D-265](../decisions.md#records-and-trust)). | When an annotator answers a field, PACHA writes an Answer record in an envelope of eight fields ([D-580](../decisions.md#records-and-trust)). |
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers with the consensus rule ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](../decisions.md#technology-of-the-modules)). |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes to the record files and answers queries from SQLite read models rebuilt from them ([D-265](../decisions.md#records-and-trust), [D-1050](../decisions.md#technology-of-the-modules)). |
| anticorruption layer | A translation layer that keeps an outside system's model out of a module's own model. | Synchronisation and membership keeps file identifiers and permission formats of the storage providers out of its model ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| person | A person of the organisation who works with PACHA in any role: annotator, expert, specialist, coordinator or ML practitioner. She is retired by status and never deleted while work points at her. | A volunteer who annotates is a person with the annotator role ([D-397](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| specialist | A person invited for hard cases only. The coordinator grants the role with an end date, and the specialist answers fields that an expert escalates to her by name. | A specialist granted until 31 December 2026 answers escalated fields until that date ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| arrival check | The check that every computer makes on each record when it reaches the cloud store: whether its author still had access, the role the act needs and a valid computer key at the record's arrival time ([D-370](../decisions.md#records-and-trust)). | A record from a person whose role ended before its arrival fails the check and stays in the history, marked not counted. |
| notary stamp | A signed time certificate from an outside time-stamp authority. The later of a record file's two stamps fixes when the file arrived (TC-16). | Two notaries stamp every record file, and no computer's own clock decides anything ([D-371](../decisions.md#records-and-trust)). |
| computer key | The signing key of one of a person's computers. A computer makes one key for each organisation, so that no key links a person's organisations ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). | A person with two organisations has two keys on one laptop. |
| founding record | The first record of an organisation's store, signed by its founder: the organisation's name and its first coordinator. A founding record never changes. | A new member's PACHA opens a folder only when its founding record carries its founder's valid signature ([D-773](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| join code | The short text that a coordinator sends to an invited person. A join code carries the organisation's storage client and the fingerprint of the founding record ([D-898](../decisions.md#phase-2-requirements-september-to-november-2026)). | A new member pastes the join code before the first sign-in. |
| storage client | The registration in the storage's console through which PACHA reaches people's storage ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). | Each organisation registers its own storage client, and its members receive it through a join code. |
| coordinators' folder | The part of the cloud store that holds exact coordinates, contact details and original media with GPS. Only coordinators can open it ([D-354](../decisions.md#privacy-and-storage)). | A person who loses the coordinator role loses this folder at once. |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](../decisions.md#technology-of-the-modules)). |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid with its aggregates as units, Media's a diamond of integration tests over real folders, and those of Publication and analysis a reversed pyramid that exports a package and validates it (QA-7). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | Models and datasets is a domain model: a dataset version's draw, an acceptance against its targets and a run's states are its units. |
| derived association | An association that PACHA computes from links it already holds and never records. Its pair entry gives its kind and its rule. | A batch's /survey is the one survey that holds every sequence of the batch, or none (A109). |

## What the module is

The following table gives the module's type and the patterns for its logic, architecture and tests, which Learning Domain-Driven Design, Ch. 10, picks for it:

| Property | Value |
| --- | --- |
| Type | core module |
| Business logic | Event-sourced domain model |
| Architecture | CQRS, with the storage provider behind an anticorruption layer |
| Tests | Testing pyramid |
| Concepts in the model | 3 |
| Pairs reviewed here | 6 |

The module reads the data of other modules only through read-only views in the shared kernel, and the import checker refuses any other read ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what it reads:

| Module | Concepts read |
| --- | --- |
| BC1 Annotation | TaxonomicGroup, Assignment, Batch |
| BC5 Media | Sequence, Media, BackupPlace |

The module also reads each module's verdict on the records it applies (BC1, BC3, BC4, BC5, BC6).

## Concepts

The following tables list the 3 concepts of the module by area of the model. Kind says whether a concept is independent, which makes sense alone, or dependent, which needs a partner named when it is created:

### Organisation and people

| Concept | Kind | What it is |
| --- | --- | --- |
| Organisation (C20) | independent | A group that runs camera traps with PACHA, such as a conservation group. Its members, store, consensus rule and data are kept apart from every other organisation. |
| Person (C9) | independent | A person of the organisation who works with PACHA, in any role: annotator, expert, specialist, coordinator or ML practitioner. |
| RoleGrant (C21) | dependent | One role given to one person for a span of time, such as the specialist role given to one person until 31 December 2026. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| Organisation | name | String, 1 | Unique. |
| Organisation | defaultDataLicence | String, 0..1 | - |
| Organisation | defaultMediaLicence | String, 0..1 | - |
| Organisation | recycleBinDays | Integer, 1 | Initial value 30. |
| Organisation | defaultGroupingInterval | Duration, 1 | Initial value 30 seconds. |
| Organisation | arrivalPhotoTolerance | Duration, 1 | Initial value 30 minutes. |
| Organisation | stationJoinMetresWithName | Real, 1 | Initial value 100. |
| Organisation | stationJoinMetresAnyName | Real, 1 | Initial value 30. |
| Organisation | farCoordinatesMetres | Real, 0..1 | - |
| Organisation | assignmentIdleDays | Integer, 1 | Initial value 14. |
| Organisation | reminderFieldCount | Integer, 1 | Initial value 50. |
| Organisation | reminderWaitDays | Integer, 1 | Initial value 3. |
| Organisation | includesPeopleMedia | Boolean, 1 | Initial value false. |
| Organisation | allowsClipSound | Boolean, 1 | Initial value false. |
| Organisation | framesPerSecond | Real, 1 | Initial value 1. |
| Organisation | cropsPerTrack | Integer, 1 | Initial value 40. |
| Organisation | testShare | Real, 1 | Initial value 0.2. |
| Organisation | minimumHeldBackStations | Integer, 1 | Initial value 3. |
| Organisation | maximumDraws | Integer, 1 | Initial value 100000. |
| Organisation | minimumCrops | Integer, 1 | Initial value 150. |
| Organisation | defaultThreshold | Real, 1 | Initial value 0.5. |
| Organisation | defaultIndependenceInterval | Duration, 1 | Initial value 30 minutes. |
| Organisation | minimumStationsWithEffort | Integer, 1 | Initial value 20. |
| Organisation | minimumDetectionsPerSpecies | Integer, 1 | Initial value 20. |
| Organisation | nationalThreatList | String, 0..1 | - |
| Organisation | expertsCheckSize | Integer, 1 | Initial value 100. |
| Organisation | calibrationClockOn | Boolean, 1 | Derived: calibrationSchedule->notEmpty(). While true, the Clock prepares calibrations; a coordinator still accepts each one. |
| Organisation | hasActiveExpert | Boolean, 1 | Derived: True while an Active person holds an expert grant in force; while false, the waiver of [D-273](../decisions.md#phase-2-requirements-september-to-november-2026) applies. |
| Organisation | minimumEffort | Integer, 0..1 | - |
| Organisation | inferenceTimeLimit | Duration, 1 | Initial value 8 hours. |
| Organisation | inferenceFrameStride | Integer, 0..1 | - |
| Organisation | calibrationSchedule | Schedule, 0..1 | - |
| Person | displayName | String, 0..1 | Unique. |
| Person | fullName | String, 0..1 | - |
| Person | contact | String, 0..1 | - |
| Person | status | PersonStatus, 1 | Initial value Active. |
| Person | anonymised | Boolean, 1 | Initial value false. |
| Person | language | InterfaceLanguage, 1 | - |
| Person | lastBatchSize | Integer, 0..1 | - |
| Person | lastReviewBatchSize | Integer, 0..1 | - |
| Person | medianTimeWithProposals | Duration, 0..1 | Derived: Median time of her answers given with proposals shown; used to recommend batches. |
| Person | medianTimeWithoutProposals | Duration, 0..1 | Derived: The same for answers given without proposals. |
| Person | awaitingRole | Boolean, 1 | Derived: True for a member with no grant in force; the coordinators are alerted to give her one. |
| RoleGrant | role | Role, 1 | - |
| RoleGrant | validity | `Interval<DateTime>`, 1 | - |
| RoleGrant | removedAt | DateTime, 0..1 | - |
| RoleGrant | escalationDays | Integer, 0..1 | - |
| RoleGrant | reviewBatchDays | Integer, 0..1 | - |
| RoleGrant | state | RoleGrantState, 1 | Derived: Withdrawn once removed; Expired after a specialist's end date; Granted otherwise. |

## Kept outside the conceptual model

The module also keeps the following items, which the model leaves out:

| Item | Why the model leaves it out |
| --- | --- |
| Record, Record file, Notary stamp, Witness record, Bundle, Outbox, Person file, Blanking act | S9: Storage and communication: how facts are stored, sealed and moved between computers. The model keeps the facts, and the record envelope of eight fields carries the author and the time of each one ([D-580](../decisions.md#records-and-trust)). |
| Computer key, Spare key, Countersignature, Storage client, Join code, Founding record | S10: Identity, trust and access to the store are a security profile, kept out of the domain like an account. Each organisation registers its own storage client, and a computer makes one key for each organisation ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026), [D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Refused act, Late act group | S13: Messages between computers and screens. A record that fails the arrival check stays in the history, marked not counted, where a coordinator may count it ([D-370](../decisions.md#records-and-trust)). Answers are the exception: a discard or a late count changes whether an answer votes, so Answer keeps that state ([D-900](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## Rules

The module guards the following rules:

- Nothing in the store is overwritten or deleted in place: a change is a new record that supersedes the last one, and a removal is a record (TC-10, [D-226](../decisions.md#privacy-and-storage)). Only model weights, the local copies of archived media and an anonymised person's name and contact are ever removed (TC-10).
- Every record travels in a signed record file that never changes after upload; each file names its computer's key, its number in that computer's series and its predecessor's fingerprint (TC-15, [D-581](../decisions.md#records-and-trust)).
- A record counts only if it passes the arrival check against the state at its arrival time; a record that fails stays in the history, marked not counted, with its reason ([D-370](../decisions.md#records-and-trust)).
- No computer's clock decides anything: a file's arrival time is the later of its two RFC 3161 stamps, or a coordinator's signed witness of when PACHA received the file, while no time-stamp authority answers (TC-16, [D-597](../decisions.md#phase-2-requirements-september-to-november-2026), [D-599](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Every computer replays records in the order the cloud stamped them, so computers that hold the same record files reach the same verdicts ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026), QA-4).
- A file signed by a revoked key with neither stamp nor witness counts for nothing, and records signed before a revocation stay valid ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026), [D-361](../decisions.md#records-and-trust)).
- Where a record arrives twice, the copy with the earliest stamp counts ([D-601](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Two persons of one organisation never share a display name; a specialist grant always has an end date, and only a specialist grant carries time limits ([D-777](../decisions.md#phase-2-requirements-september-to-november-2026), [D-270](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Every version of PACHA reads every earlier record format, and no record file is ever rewritten ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A person who loses the coordinator role loses the coordinators' folder at once ([D-354](../decisions.md#privacy-and-storage), QA-0).

The concepts carry the following invariants:

- I-80, Organisation: No two models of an organisation share name, version and size ([D-818](../decisions.md#phase-2-requirements-september-to-november-2026): A model's size and input size are run settings; each size is a model of its own).
- I-81, Organisation: Two deployments that are not deleted never share a code ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026): One rule for every restore of a camera, deployment or survey: PACHA names each conflict with a fix).
- I-82, Organisation: Two surveys that are not deleted never share a name ([D-674](../decisions.md#phase-2-requirements-september-to-november-2026): One rule for every restore of a camera, deployment or survey: PACHA names each conflict with a fix).
- I-01, Person: Two persons of one organisation who have written their display names never share one ([D-777](../decisions.md#phase-2-requirements-september-to-november-2026): Sign-up asks for a full name beside a display name; display names are unique inside one organisation only).
- I-02, RoleGrant: A specialist grant always has an end date and both time limits, and only a specialist grant carries time limits ([D-270](../decisions.md#phase-2-requirements-september-to-november-2026): Specialist: a person invited for hard cases, granted with an end date, answering escalated fields within a time limit; [D-511](../decisions.md#phase-2-requirements-september-to-november-2026): At a specialist's time limit PACHA hands her review assignment back, reason 'her time ran out'; no new state).

### States and transitions

The following table lists the concepts whose state changes, with the transitions and how PACHA keeps each state, citing the section of Object-Oriented Analysis and Design for Information Systems that applies:

| Concept | State attribute | States | Transitions | How the state is kept |
| --- | --- | --- | --- | --- |
| Person | status | Active, Inactive | Active -> Inactive: a coordinator sets her inactive (UC-36); Inactive -> Active: a coordinator grants her a role again (UC-36 V3) | Stable transition (§9.3.1): a state attribute; anonymising is a separate mark. |
| RoleGrant | state | Granted, Expired, Withdrawn | Granted -> Expired: a specialist's end date passes ([D-278](../decisions.md#phase-2-requirements-september-to-november-2026)); Granted -> Withdrawn: a coordinator removes the role (UC-36) | Derived (§8.2.3) from the validity and the removal, a fact gained once (§9.3.2). |

### Enumerations

The following table lists the closed lists of values that the concepts use:

| Enumeration | Values | Decision |
| --- | --- | --- |
| RoleGrantState | Granted, Expired, Withdrawn | [D-278](../decisions.md#phase-2-requirements-september-to-november-2026): A specialist's account stays after the collaboration; her role expires at its end date; a coordinator may grant it again |
| PersonStatus | Active, Inactive | [D-769](../decisions.md#phase-2-requirements-september-to-november-2026): Setting a person inactive withdraws her folders; her PACHA deletes the organisation's media on her computer |
| InterfaceLanguage | Spanish, English | [D-775](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA starts in the computer's language, Spanish or English; she changes it later from her own record |
| CalibrationFrequency | every week, every month | [D-712](../decisions.md#phase-2-requirements-september-to-november-2026): A calibration is made by hand and changes nothing until a coordinator accepts it; the Clock, off by default, may prepare one. How often the Clock prepares a calibration (UC-47 V4). |

### Primitives

The following table lists the values built from several parts:

| Primitive | Structure | Rule |
| --- | --- | --- |
| Schedule | frequency: CalibrationFrequency; day, hour: Integer | The day runs from 1 to 7 for every week and from 1 to 28 for every month, and the hour from 0 to 23. |

## Pairs

The following 6 entries give one pair each, the riskiest first ([D-1032](../decisions.md#the-model-and-how-it-is-reviewed)). A pair whose concepts sit in two modules appears in the module that needs the pair most, and the other module lists it at the end of its page.

### P166: Organisation and ConsensusRule (A204)

```mermaid
classDiagram
    Organisation "organisationRuled 0..1" -- "ruleInForce 1" ConsensusRule
```

- Reading: An organisation has one rule version in force, its latest. A rule version is in force for its organisation, or no longer.
- Derivation: `self.ruleVersions->last()`
- Kind: derived association.
- Decisions:
  - [D-694](../decisions.md#phase-2-requirements-september-to-november-2026): Every computer replays answers, rule versions and calibrations in the order the cloud stamped them.

### P61: Organisation and Person (A29)

```mermaid
classDiagram
    Organisation "organisation 1" -- "members *" Person
```

- Reading: An organisation has many members. A person record belongs to one organisation; the same human in two organisations has two records.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-885](../decisions.md#phase-2-requirements-september-to-november-2026): A computer makes one key per organisation, so no key links a person's organisations.
  - [D-773](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA opens the folders whose founding record carries its founder's valid signature; a person may join several organisations.

### P62: Person and RoleGrant (A30)

```mermaid
classDiagram
    Person "person 1" -- "roleGrants *" RoleGrant
```

- Reading: A person holds many role grants over time, several at once. A role grant belongs to one person.
- Decisions:
  - [D-199](../decisions.md#phase-2-requirements-september-to-november-2026): The person record stays in the domain; volunteer and expert are roles, neither states nor subtypes.
  - [D-397](../decisions.md#phase-2-requirements-september-to-november-2026): The specialist is a role of a person; a volunteer is no longer listed as a role.
  - [D-774](../decisions.md#phase-2-requirements-september-to-november-2026): A person nobody recorded is a member awaiting a role; the coordinators are alerted to give her one.

### P130: Person and Contributor (A53)

```mermaid
classDiagram
    Person "member 0..1" -- "credits *" Contributor
```

- Reading: A member is credited in many surveys. A contributor is one member, or a name typed by hand.
- Decisions:
  - [D-607](../decisions.md#phase-2-requirements-september-to-november-2026): A survey's area is derived from its deployments' places; contributors are members chosen or people and institutions typed.
  - [D-928](../decisions.md#phase-2-requirements-september-to-november-2026): Contributor names typed by hand stay with coordinators; a survey's species list counts only Final fields.

### P134: Card and Person (A195)

```mermaid
classDiagram
    Card "cardsImported *" -- "importedBy 0..1" Person
```

- Reading: A card is imported by the person who imported its last medium, or by nobody when it was lost. A person has imported many cards.
- Rule: The importedBy of the medium of the card imported last
- Kind: derived association.
- Decisions:
  - [D-197](../decisions.md#phase-2-requirements-september-to-november-2026): Media import and recognition import are not concepts; who transferred a file and when are attributes of Media.
  - [D-833](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA runs the current models over every card right after its import; each sequence is run once per model version.

### P187: Person and InferenceRun (A141)

```mermaid
classDiagram
    Person "startedBy 0..1" -- "inferenceRunsStarted *" InferenceRun
```

- Reading: A person starts many runs. A run is started by one person, or by PACHA itself after an import.
- Decisions:
  - [D-833](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA runs the current models over every card right after its import; each sequence is run once per model version.
  - [D-835](../decisions.md#phase-2-requirements-september-to-november-2026): After an annotator recomputes a sequence, everyone else keeps the result made with the usual settings.

## Pairs reviewed in another module

The following table lists the pairs that reach this module and appear on another page:

| Pair | Concepts | Reviewed in |
| --- | --- | --- |
| P150 | Person - FieldOfASequence (A91) | [Annotation](annotation.md#p150-person-and-fieldofasequence-a91) |
| P167 | ConsensusRule - Person (A206) | [Annotation](annotation.md#p167-consensusrule-and-person-a206) |
| P165 | Organisation - ConsensusRule (A113) | [Annotation](annotation.md#p165-organisation-and-consensusrule-a113) |
| P157 | Person - MessageErasure (A99) | [Annotation](annotation.md#p157-person-and-messageerasure-a99) |
| P168 | Person - Calibration (A117) | [Annotation](annotation.md#p168-person-and-calibration-a117) |
| P225 | Organisation - ObservationField (A186) | [Annotation](annotation.md#p225-organisation-and-observationfield-a186) |
| P230 | Organisation - TaxonomicGroup (A197) | [Annotation](annotation.md#p230-organisation-and-taxonomicgroup-a197) |
| P143 | Person - TaxonomicGroup (A68) | [Annotation](annotation.md#p143-person-and-taxonomicgroup-a68) |
| P144 | Person - ThreatCategoryProposal (A70) | [Annotation](annotation.md#p144-person-and-threatcategoryproposal-a70) |
| P152 | Assignment - Person (A8) | [Annotation](annotation.md#p152-assignment-and-person-a8) |
| P153 | Assignment - Person (A25) | [Annotation](annotation.md#p153-assignment-and-person-a25) |
| P155 | Person - Message (A97) | [Annotation](annotation.md#p155-person-and-message-a97) |
| P162 | Person - PrioritisedSet (A108) | [Annotation](annotation.md#p162-person-and-prioritisedset-a108) |
| P170 | Person - Reliability (A120) | [Annotation](annotation.md#p170-person-and-reliability-a120) |
| P226 | Organisation - SpeciesGroup (A187) | [Annotation](annotation.md#p226-organisation-and-speciesgroup-a187) |
| P141 | Person - NotPublicMark (A62) | [Annotation](annotation.md#p141-person-and-notpublicmark-a62) |
| P146 | Person - Answer (A11) | [Annotation](annotation.md#p146-person-and-answer-a11) |
| P156 | Person - Message (A98) | [Annotation](annotation.md#p156-person-and-message-a98) |
| P159 | Person - ReviewQueueEntry (A105) | [Annotation](annotation.md#p159-person-and-reviewqueueentry-a105) |
| P169 | Audit - Person (A118) | [Annotation](annotation.md#p169-audit-and-person-a118) |
| P242 | Calibration - Person (A239) | [Annotation](annotation.md#p242-calibration-and-person-a239) |
| P194 | AcceptanceTarget - Person (A223) | [Models and datasets](models-and-datasets.md#p194-acceptancetarget-and-person-a223) |
| P178 | AutomationWithdrawal - Person (A218) | [Models and datasets](models-and-datasets.md#p178-automationwithdrawal-and-person-a218) |
| P203 | Person - RequestWithdrawal (A160) | [Models and datasets](models-and-datasets.md#p203-person-and-requestwithdrawal-a160) |
| P188 | Person - Evaluation (A144) | [Models and datasets](models-and-datasets.md#p188-person-and-evaluation-a144) |
| P189 | Person - Verdict (A146) | [Models and datasets](models-and-datasets.md#p189-person-and-verdict-a146) |
| P196 | TrainingRun - Person (A26) | [Models and datasets](models-and-datasets.md#p196-trainingrun-and-person-a26) |
| P202 | Person - RetrainingRequest (A159) | [Models and datasets](models-and-datasets.md#p202-person-and-retrainingrequest-a159) |
| P204 | Person - RetrainingScope (A163) | [Models and datasets](models-and-datasets.md#p204-person-and-retrainingscope-a163) |
| P210 | Person - DatasetVersion (A169) | [Models and datasets](models-and-datasets.md#p210-person-and-datasetversion-a169) |
| P227 | Organisation - Model (A188) | [Models and datasets](models-and-datasets.md#p227-organisation-and-model-a188) |
| P228 | Organisation - AcceptanceTarget (A189) | [Models and datasets](models-and-datasets.md#p228-organisation-and-acceptancetarget-a189) |
| P229 | Organisation - LineOfVersions (A190) | [Models and datasets](models-and-datasets.md#p229-organisation-and-lineofversions-a190) |
| P253 | ModelDecision - Person (A250) | [Models and datasets](models-and-datasets.md#p253-modeldecision-and-person-a250) |
| P128 | EpicollectEntry - Person (A193) | [Field register](field-register.md#p128-epicollectentry-and-person-a193) |
| P216 | Organisation - Camera (A177) | [Field register](field-register.md#p216-organisation-and-camera-a177) |
| P217 | Organisation - Station (A178) | [Field register](field-register.md#p217-organisation-and-station-a178) |
| P218 | Organisation - Survey (A179) | [Field register](field-register.md#p218-organisation-and-survey-a179) |
| P219 | Organisation - Owner (A180) | [Field register](field-register.md#p219-organisation-and-owner-a180) |
| P220 | Organisation - CameraMake (A181) | [Field register](field-register.md#p220-organisation-and-cameramake-a181) |
| P221 | Organisation - Purpose (A182) | [Field register](field-register.md#p221-organisation-and-purpose-a182) |
| P222 | Organisation - Locality (A183) | [Field register](field-register.md#p222-organisation-and-locality-a183) |
| P223 | Organisation - Habitat (A184) | [Field register](field-register.md#p223-organisation-and-habitat-a184) |
| P257 | Organisation - MemoryCard (A254) | [Field register](field-register.md#p257-organisation-and-memorycard-a254) |
| P132 | Media - Person (A27) | [Media](media.md#p132-media-and-person-a27) |
| P142 | Person - BackupPlace (A63) | [Media](media.md#p142-person-and-backupplace-a63) |
| P224 | Organisation - BackupPlace (A185) | [Media](media.md#p224-organisation-and-backupplace-a185) |
