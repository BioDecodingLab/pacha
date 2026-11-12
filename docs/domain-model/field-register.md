<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Field register (BC4)

## Overview

This page holds the 20 concepts of the Field register (BC4), its rules and one entry for each of its 42 pairs. The module keeps the record of the field work: cameras and their events, stations, surveys, and the deployments rebuilt from the visits that the field team logs in Epicollect5, with the sampling effort in trap-nights. The module is an active record behind a service layer, with Peewee over its own SQLite file, because the data structures are complex and the rules are fixed validations and rebuilds ([D-1050](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The module reads Epicollect5 through its read-only interface, and a coordinator confirms every entry that PACHA maps ([D-363](../decisions.md#phase-2-requirements-september-to-november-2026)). The module serves record_reference_distance, writes its own record of the act, and leaves Media to react to that record ([D-1088](../decisions.md#design-points-fixed-before-the-code)). The photo that measures a camera clock's error is the «control photo», and its concept is ControlPhoto ([D-1086](../decisions.md#design-points-fixed-before-the-code)).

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
| derived association | An association that PACHA computes from links it already holds and never records. Its pair entry gives its kind and its rule. | A batch's /survey is the one survey that holds every sequence of the batch, or none (A109). |
| state machine | The states that an object passes through and the events that move it from one state to another. | A camera moves from Registered to Deployed when its deployment is saved (UC-13). |
| enumeration | A type whose values form a closed list. | DeploymentState holds the four states of a deployment: Active, Ended, Ingested and Archived. |
| primitive | A value built from several parts under a rule of its own, used as the type of an attribute. | Position is a primitive: a latitude and a longitude in WGS84 decimal degrees. |
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple. | Media keeps cards, media and sequences as active records, and a medium from a card carries 22 attributes. |
| layered architecture | An architecture that stacks the code in layers, such as presentation, business logic and data access, each layer calling only the one below it. | The Field register puts a service layer between its screens and its active records, and the Desktop shell uses three layers. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| deployment | One camera at one station for one continuous period, from its placement to its retrieval ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). | A deployment ran from 15 May to 25 June 2025, and its card holds 34 files. |
| station | A point of the study area where one or two cameras stand, named by the organisation. A station is the test unit of a dataset version. | Two cameras at one station count once in the sampling effort ([D-395](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| survey | A campaign of deployments run together over one period with one design. A survey is the unit over which sampling effort is summed ([D-313](../decisions.md#phase-2-requirements-september-to-november-2026)). | A deployment may belong to several surveys, and each survey counts only the nights inside its own period ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| visit | One visit of the field team to a deployment: a placement, a revision, a retrieval, a swap or a relocation. | A technician's retrieval of a camera is one visit, read from an Epicollect entry or typed by a coordinator. |
| control photo | A photo of the camera's screen, or of a phone that shows the time, taken at installation, at each revision and at retrieval. A control photo lets anyone measure the camera clock's error later ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed), [D-1086](../decisions.md#design-points-fixed-before-the-code)). | At a revision the team takes the control photo after correcting the clock. |
| period without work | Days inside a deployment when its camera did not work. Periods without work stay out of the sampling effort ([D-648](../decisions.md#phase-2-requirements-september-to-november-2026)). | A camera found off at a revision leaves a period without work from its last known working moment. |
| trap-night | One camera working for one night, the unit of sampling effort. | A camera that works for 30 nights gives 30 trap-nights. |
| owner | Who owns a camera, optional, chosen from the owners already recorded or typed. | A partner project owns two of the organisation's cameras. |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](../decisions.md#technology-of-the-modules)). |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid with its aggregates as units, Media's a diamond of integration tests over real folders, and those of Publication and analysis a reversed pyramid that exports a package and validates it (QA-7). |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes to the record files and answers queries from SQLite read models rebuilt from them ([D-265](../decisions.md#records-and-trust), [D-1050](../decisions.md#technology-of-the-modules)). |
| analysis pattern | A proven arrangement of classes for a modelling problem that recurs. | A person's status follows the Temporal pattern and keeps each change with its arrival. |
| Epicollect5 | The phone form in which the field team logs its visits. PACHA reads it through its read-only interface ([D-363](../decisions.md#phase-2-requirements-september-to-november-2026)). | A retrieval logged on the phone becomes a visit of the deployment it ends. |
| Peewee | A Python library that maps each row of a SQLite table to an object, the mapper of an active record. | The Field register and Media load and save their rows with Peewee ([D-1087](../decisions.md#design-points-fixed-before-the-code)). |

## What the module is

The following table gives the module's type and the patterns for its logic, architecture and tests, which Learning Domain-Driven Design, Ch. 10, picks for it:

| Property | Value |
| --- | --- |
| Type | supporting module |
| Business logic | Active record |
| Architecture | Layered architecture with an application (service) layer, and CQRS for its two stores |
| Tests | Testing diamond |
| Concepts in the model | 20 |
| Pairs reviewed here | 42 |

The module reads the data of other modules only through read-only views in the shared kernel, and the import checker refuses any other read ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what it reads:

| Module | Concepts read |
| --- | --- |
| BC2 Synchronisation and membership | Person, Organisation |
| BC5 Media | Card, Media, VerifiedCopy |
| BC1 Annotation | FieldOfASequence, SpeciesConsensusSetting, Batch |

## Concepts

The following tables list the 20 concepts of the module by area of the model. Kind says whether a concept is independent, which makes sense alone, or dependent, which needs a partner named when it is created:

### Field work

| Concept | Kind | What it is |
| --- | --- | --- |
| Camera (C1) | independent | One camera trap the organisation uses, known by the label written on it, such as CAM 205. |
| CameraEvent (C30) | dependent | One dated thing that happened to a camera, such as «retrieved and failed» on 2 June 2026, from which its state follows. |
| CameraMake (C31) | independent | A camera manufacturer on the list the coordinator extends, such as Browning. |
| CameraModel (C32) | dependent | A model of one make on the list the coordinator extends, make first. |
| Owner (C33) | independent | Who owns a camera, such as the organisation itself or a partner project. |
| CameraSpelling (C34) | dependent | One way the field register writes a camera's name, such as «CAM205» for CAM 205, kept so the next register finds the camera. |
| Station (C22) | independent | A point of the study area where one or two cameras stand, named by the organisation, such as RIV03. |
| Locality (C23) | independent | A named area of the organisation's archive that holds several stations, such as Cloud Forest Reserve. |
| Habitat (C24) | independent | A kind of place a station stands in, such as páramo, known to members by number only. |
| Survey (C4) | independent | A campaign of deployments run together over one period with one design, such as Survey 2025. |
| Contributor (C35) | dependent | A person or institution credited in a survey, such as a partner project, chosen among members or typed by hand. |
| Deployment (C2) | dependent | One camera at one station for one continuous period, from its placement to its retrieval, such as CAM 205 at RIV07. |
| Visit (C19) | dependent | One visit of the field team to a deployment: a placement, revision, retrieval, swap or relocation, read from one Epicollect entry or typed by hand. |
| EpicollectEntry (C79) | dependent | The Epicollect entry a visit was read from, such as the retrieval of CAM 205 at RIV07, created on the phone on 2 June 2026 and uploaded that evening. |
| PeriodWithoutWork (C25) | dependent | Days inside a deployment when its camera did not work, left out of the sampling effort. |
| Purpose (C26) | independent | A reason for a visit on the list the field form offers, such as bait or carcass check. |
| Carcass (C27) | dependent | A carcass found or supplied at a visit, which sets the deployment's featureType and baitUse. |
| ControlPhoto (C28) | dependent | A photo that measures the camera clock's error at a visit: a photo of the camera's screen or of a phone showing the time, or the visit's arrival photo once a coordinator confirms that it shows the team arriving. |
| KeptAnswer (C29) | dependent | An answer of the field form that PACHA keeps as written without reading a meaning from it, such as a note on the weather. |
| MemoryCard (C118) | independent | One memory card the organisation owns, known by the id written on it, which the field form offers in its two card questions. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| Camera | identifier | String, 1 | - |
| Camera | serialNumber | String, 0..1 | - |
| Camera | comment | String, 0..1 | - |
| Camera | state | CameraState, 1 | Derived: Deployed while a deployment of the camera that is not deleted is Active; otherwise the state left by its latest event that no correction undid. |
| Camera | deletedAt | DateTime, 0..1 | - |
| CameraEvent | kind | CameraEventKind, 1 | - |
| CameraEvent | date | Date, 1 | - |
| CameraEvent | lastVerifiedWorking | Date, 0..1 | - |
| CameraEvent | reason | String, 0..1 | - |
| CameraMake | name | String, 1 | Unique. |
| CameraModel | name | String, 1 | - |
| Owner | name | String, 1 | Unique. |
| Owner | code | String, 1 | Unique. |
| CameraSpelling | text | String, 1 | - |
| Station | code | String, 1 | Unique. |
| Station | locationName | String, 0..1 | - |
| Station | position | Position, 0..1 | - |
| Station | generalisedPosition | Position, 0..1 | Derived: The position at about 1 km, or about 11 km once the station is protected or in any file that leaves PACHA. Empty when the position is. |
| Station | altitudeMetres | Real, 0..1 | - |
| Station | heightBand | String, 0..1 | Derived: The 500 m band of the altitude, such as 3500–4000 m, which every member sees. Empty when the altitude is. |
| Station | distanceToNearestRoadMetres | Real, 0..1 | - |
| Station | distanceToNearestSettlementMetres | Real, 0..1 | - |
| Station | protectedSince | DateTime, 0..1 | - |
| Station | randomCode | String, 0..1 | - |
| Locality | number | Integer, 1 | Unique. |
| Locality | name | String, 1 | - |
| Habitat | number | Integer, 1 | Unique. |
| Habitat | name | String, 1 | - |
| Survey | name | String, 1 | - |
| Survey | code | String, 1 | Unique. |
| Survey | period | `Interval<Date>`, 1 | - |
| Survey | samplingDesign | SamplingDesign, 0..1 | - |
| Survey | area | Extent, 0..1 | Derived: The smallest rectangle that holds its deployments' stations, from their exact positions; coordinators see it. Empty while none of its deployments' stations has a position. |
| Survey | generalisedArea | Extent, 0..1 | Derived: The same rectangle from the stations' generalised positions, which experts and specialists see; annotators and ML practitioners see none. Empty while none of its deployments' stations has a position. |
| Survey | trapNights | Integer, 1 | Derived: Nights of its deployments inside its period, without periods without work, worked without data or unrecoverable time. |
| Survey | deletedAt | DateTime, 0..1 | - |
| Contributor | name | String, 0..1 | - |
| Contributor | role | String, 1 | - |
| Contributor | kind | ContributorKind, 1 | - |
| Deployment | code | String, 1 | - |
| Deployment | period | `Interval<DateTime>`, 1 | - |
| Deployment | utcOffset | Duration, 1 | - |
| Deployment | cameraDelay | Duration, 0..1 | - |
| Deployment | captureSetting | String, 0..1 | - |
| Deployment | cameraHeight | Real, 0..1 | - |
| Deployment | cameraTilt | Real, 0..1 | - |
| Deployment | cameraHeading | Real, 0..1 | - |
| Deployment | detectionDistance | Real, 0..1 | - |
| Deployment | angleOfViewDegrees | Real, 0..1 | - |
| Deployment | markedAreaSquareMetres | Real, 0..1 | - |
| Deployment | setupBy | String, 0..1 | - |
| Deployment | noMediaReason | String, 0..1 | - |
| Deployment | state | DeploymentState, 1 | Derived: From its visits, its cards and their verified copies (state section). |
| Deployment | endCause | EndCause, 0..1 | Derived: the kind of self.endingEvent; relocated or swapped when its last visit is a relocation or a swap. |
| Deployment | trapNights | Integer, 1 | Derived: Nights of its period, without periods without work, worked without data, unrecoverable time and media in the recycle bin or erased. For an Active deployment, the nights to date. |
| Deployment | coveredTrapNights | Integer, 1 | Derived: The trap-nights covered by its imported cards, which the detection rates use (UC-22, UC-23). |
| Deployment | featureType | FeatureType, 0..1 | Derived: Carcass when a visit found or supplied one; empty otherwise (Camtrap DP featureType). |
| Deployment | baitUse | Boolean, 1 | Derived: True when a visit of the deployment records a carcass as supplied, «Suministrada» ([D-655](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Deployment | timestampIssues | Boolean, 1 | Derived: True when some of its media have unrecoverable time (Camtrap DP timestampIssues). |
| Deployment | deletedAt | DateTime, 0..1 | - |
| Visit | moment | DateTime, 1 | - |
| Visit | action | VisitAction, 1 | - |
| Visit | cameraFound | Boolean, 1 | Initial value true. |
| Visit | cameraOn | Boolean, 0..1 | - |
| Visit | photoDates | `Interval<Date>`, 0..1 | - |
| Visit | clockFoundWrong | Boolean, 0..1 | - |
| Visit | cameraTimeBeforeCorrection | DateTime, 0..1 | - |
| Visit | addedByHand | Boolean, 1 | Derived: True when it has no Epicollect entry. |
| Visit | clockDisagrees | Boolean, 1 | Derived: True when the visit shows a clock error: its control photos disagree with the typed time, its answers say that the team found the clock wrong, or its clockOffsetOnArrival lies outside the organisation's arrivalPhotoTolerance. Only those visits go to the clock correction. |
| Visit | clockOffsetOnArrival | Duration, 0..1 | Derived: The camera's time minus the visit's time when the team arrived, from the visit's two answers on the clock. A visit that carries none takes it from its arrival photo, the last file the camera recorded before the visit's control photo, once a coordinator confirms that the photo shows the team arriving. When the control photos came from a phone, the arrival photo is the card's last file in the camera's numbering; when the camera recorded a file after the clock was corrected, it is the last file before the jump the correction left ([D-1094](../decisions.md#design-points-fixed-before-the-code)). The clock was right when that photo's time lies within the organisation's arrivalPhotoTolerance of the visit's time. |
| EpicollectEntry | identifier | String, 1 | Unique. |
| EpicollectEntry | createdAt | DateTime, 1 | - |
| EpicollectEntry | uploadedAt | DateTime, 1 | - |
| EpicollectEntry | importedAt | DateTime, 1 | - |
| EpicollectEntry | noLongerInEpicollect | Boolean, 1 | Initial value false. |
| EpicollectEntry | stationName | String, 1 | - |
| EpicollectEntry | gpsReading | Position, 0..1 | - |
| EpicollectEntry | altitudeMetres | Real, 0..1 | - |
| PeriodWithoutWork | period | `Interval<DateTime>`, 1 | - |
| PeriodWithoutWork | origin | PeriodOrigin, 1 | Derived: Recorded by hand when it has no visit; found off at a revision when its visit is a revision; failed retrieval when its visit is a retrieval or a swap. |
| PeriodWithoutWork | reason | String, 0..1 | - |
| PeriodWithoutWork | nights | Integer, 1 | Derived: Nights the period covers. |
| Purpose | name | String, 1 | Unique. |
| Carcass | supplied | Boolean, 1 | - |
| Carcass | animal | String, 0..1 | - |
| Carcass | weight | Real, 0..1 | - |
| Carcass | state | String, 0..1 | - |
| ControlPhoto | cameraTime | DateTime, 0..1 | - |
| ControlPhoto | realTime | DateTime, 0..1 | - |
| ControlPhoto | clockOffset | Duration, 0..1 | Derived: cameraTime minus realTime; empty when either is empty. |
| ControlPhoto | source | ControlPhotoSource, 1 | - |
| KeptAnswer | question | String, 1 | - |
| KeptAnswer | text | String, 0..1 | - |
| KeptAnswer | recording | Fingerprint, 0..1 | - |
| KeptAnswer | fileState | FileState, 1 | Initial value available. |
| KeptAnswer | fileStateSince | DateTime, 0..1 | - |
| MemoryCard | identifier | String, 1 | - |

## Kept outside the conceptual model

The module also keeps the following items, which the model leaves out:

| Item | Why the model leaves it out |
| --- | --- |
| Epicollect connection, Form mapping, Import doubt, Visit change | S11: Communication with other systems and the passing state of an import. The model keeps Visit, EpicollectEntry, KeptAnswer and CameraSpelling. A visit that breaks the rules that build deployments is a doubt, never fixed silently ([D-652](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## Rules

The module guards the following rules:

- Two cameras that are not deleted never share an identifier, and a camera's model belongs to its make ([D-620](../decisions.md#phase-2-requirements-september-to-november-2026), [D-789](../decisions.md#phase-2-requirements-september-to-november-2026), [D-623](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Two deployments of one camera that are not deleted never overlap in time ([D-198](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A deployment's placement, when it has one, is its first visit; a deployment started by a swap or a relocation has no placement and stands at the same station as the deployment before it ([D-665](../decisions.md#phase-2-requirements-september-to-november-2026), [D-652](../decisions.md#phase-2-requirements-september-to-november-2026), [D-649](../decisions.md#phase-2-requirements-september-to-november-2026), [D-613](../decisions.md#phase-2-requirements-september-to-november-2026), [D-979](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A period without work lies inside its deployment and overlaps no other period of that deployment ([D-667](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A correction of a camera event is never itself corrected ([D-624](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Deleting a camera, a deployment or a survey writes a record of removal, and every record that points at it keeps the reference ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Exact coordinates live only in the coordinators' folder; everyone else reads generalised positions ([D-354](../decisions.md#privacy-and-storage), QA-0).

The concepts carry the following invariants:

- I-03, Camera: Two cameras that are not deleted never share an identifier ([D-620](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA builds deployments from the register, reading cameras by owner and number and stations by name and GPS reading; [D-789](../decisions.md#phase-2-requirements-september-to-november-2026): A register camera whose identifier belongs to a deleted camera of the same owner proposes restoring that camera).
- I-04, Camera: A camera's model, when known, belongs to its make ([D-623](../decisions.md#phase-2-requirements-september-to-november-2026): Make and model are two lists the coordinator extends, make first; photos propose a camera's make and model).
- I-05, CameraEvent: A correction is never itself corrected ([D-624](../decisions.md#phase-2-requirements-september-to-november-2026): Undoing an event that ended a deployment reopens that deployment; an undo cannot itself be undone).
- I-55, CameraModel: Two models of one make never share a name ([D-623](../decisions.md#phase-2-requirements-september-to-november-2026): Make and model are two lists the coordinator extends, make first; photos propose a camera's make and model).
- I-83, Contributor: A contributor has its member or its typed name, exactly one ([D-607](../decisions.md#phase-2-requirements-september-to-november-2026): A survey's area is derived from its deployments' places; contributors are members chosen or people and institutions typed; [D-770](../decisions.md#phase-2-requirements-september-to-november-2026): Records name a person by her identifier; her names and contact live in person files that anonymising erases).
- I-06, Deployment: Two deployments of one camera that are not deleted never overlap in time ([D-198](../decisions.md#phase-2-requirements-september-to-november-2026): A deployment is one camera at one location for one continuous period; a stop and restart make two, tied by deploymentGroups).
- I-07, Deployment: A deployment's placement, when it has one, is its first visit; a deployment started by a swap or a relocation has no placement ([D-665](../decisions.md#phase-2-requirements-september-to-november-2026): Visits may be recorded by hand (revision, retrieval, swap, relocation); the placement is a deployment's first visit; [D-652](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA builds deployments from their visits by five rules; a visit that breaks them is a doubt, never fixed silently).
- I-08, Deployment: A deployment and the deployment before it stand at the same station ([D-613](../decisions.md#phase-2-requirements-september-to-november-2026): A camera replaced at its station ends its deployment; the new camera's deployment starts in the station's deployment group; [D-979](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA proposes as previous deployment the station's one that ended last, of the same camera when the station holds two).
- I-49, Visit: A visit that starts a deployment is a swap or a relocation, and it belongs to another deployment ([D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1; [D-613](../decisions.md#phase-2-requirements-september-to-november-2026): A camera replaced at its station ends its deployment; the new camera's deployment starts in the station's deployment group).
- I-09, PeriodWithoutWork: A period without work lies inside its deployment and overlaps no other period of that deployment ([D-667](../decisions.md#phase-2-requirements-september-to-november-2026): A period without work outside its deployment or overlapping another is refused; one covering media is warned of and kept).
- I-63, KeptAnswer: A kept answer that is not erased holds its text or its recording, never both and never neither; an erased one holds neither.

### States and transitions

The following table lists the concepts whose state changes, with the transitions and how PACHA keeps each state, citing the section of Object-Oriented Analysis and Design for Information Systems that applies:

| Concept | State attribute | States | Transitions | How the state is kept |
| --- | --- | --- | --- | --- |
| Camera | state | Registered, Deployed, Faulty, Lost, Retired | Registered -> Deployed: a deployment of the camera starts (UC-13); Deployed -> Registered: retrieved and working; Deployed -> Faulty: retrieved and failed; Deployed -> Lost: not found at a visit, lost or stolen; Registered -> Faulty: fails a check before going out; Faulty -> Registered: repaired; Lost -> Registered: recovered; Lost -> Faulty: recovered damaged; Registered -> Retired: withdrawn from use, such as returned to its owner; Faulty -> Retired: written off; Lost -> Retired: written off; any -> previous state: a correction undoes the last event | Derived from the events (§11.12.2 history) and the active deployment; the transitions are stable (§9.3.1). |
| Deployment | state | Active, Ended, Ingested, Archived | Active -> Ended: a retrieval, swap or relocation visit, or the camera recorded lost or stolen; Ended -> Ingested: the card that the ending visit took out is imported; Ingested -> Archived: its last card has a verified copy on a backup place; Archived -> Ingested: a file of the deployment no longer has a verified copy that counts: its only backup place is recorded lost, media were moved into it or added to it, or a copy failed when verified again (UC-15 V6, E8); Ended -> Active, Ingested -> Active: the event that ended it is undone | Derived (§8.2.3) from visits, cards and verified copies; stable transitions (§9.3.1). |
| KeptAnswer | fileState | available, in the recycle bin, erased | available -> in the recycle bin: a coordinator answers «no» to the yearly line (UC-51 V6); in the recycle bin -> available: restored within the days allowed; in the recycle bin -> erased: the days end | Stable transition (§9.3.1): one state attribute, the record keeps its structure. |

### Enumerations

The following table lists the closed lists of values that the concepts use:

| Enumeration | Values | Decision |
| --- | --- | --- |
| CameraState | Registered, Deployed, Faulty, Lost, Retired | [D-612](../decisions.md#phase-2-requirements-september-to-november-2026): The camera keeps five states and gains events; a coordinator may undo the last event, which records a correcting event; [D-621](../decisions.md#phase-2-requirements-september-to-november-2026): Spanish names of camera states and retrieval events: Registrada, Desplegada, Dañada, Perdida, De baja. Spanish: Registrada, Desplegada, Dañada, Perdida, De baja. |
| CameraEventKind | registered, retrieved and working, retrieved and failed, not found at a visit, lost, stolen, fails a check before going out, repaired, written off, withdrawn from use, recovered, recovered damaged, correction | [D-612](../decisions.md#phase-2-requirements-september-to-november-2026): The camera keeps five states and gains events; a coordinator may undo the last event, which records a correcting event; [D-616](../decisions.md#phase-2-requirements-september-to-november-2026): A camera has an optional owner from a list; a camera returned to its owner is withdrawn from use with that reason. The state machine records whether a camera not found was lost or stolen ([D-910](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| SamplingDesign | simpleRandom, systematicRandom, clusteredRandom, experimental, targeted, opportunistic | [D-766](../decisions.md#phase-2-requirements-september-to-november-2026): Camtrap DP holds one sampling design per package; surveys of different designs give one package each. Camtrap DP values. |
| ContributorKind | person, institution | [D-607](../decisions.md#phase-2-requirements-september-to-november-2026): A survey's area is derived from its deployments' places; contributors are members chosen or people and institutions typed |
| VisitAction | placement, revision, retrieval, swap, relocation | [D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1; [D-665](../decisions.md#phase-2-requirements-september-to-november-2026): Visits may be recorded by hand (revision, retrieval, swap, relocation); the placement is a deployment's first visit |
| DeploymentState | Active, Ended, Ingested, Archived | [D-679](../decisions.md#phase-2-requirements-september-to-november-2026): A card from a revision leaves its deployment Active; one from a retrieval makes the ended deployment Ingested; [D-863](../decisions.md#phase-2-requirements-september-to-november-2026): A card can be backed up once imported; a deployment becomes Archived when its last card is backed up |
| EndCause | retrieved and working, retrieved and failed, not found at a visit, lost, stolen, swapped, relocated | [D-666](../decisions.md#phase-2-requirements-september-to-november-2026): A retrieval that finds the camera off ends the deployment and adds a period without work from the last known working moment; [D-669](../decisions.md#phase-2-requirements-september-to-november-2026): A camera found off and left in place keeps its deployment; a theft, loss or retrieval starts a new one |
| PeriodOrigin | found off at a revision, failed retrieval, recorded by hand | [D-648](../decisions.md#phase-2-requirements-september-to-november-2026): A camera found off at a revision and left at the station keeps one deployment with a period without work; [D-666](../decisions.md#phase-2-requirements-september-to-november-2026): A retrieval that finds the camera off ends the deployment and adds a period without work from the last known working moment |
| ControlPhotoSource | visit entry, marked camera setup, picked from the card, arrival photo | [D-421](../decisions.md#phase-2-requirements-september-to-november-2026): No observation type beyond Camtrap DP's four; media showing the team at the camera get the mark camera setup; [D-650](../decisions.md#phase-2-requirements-september-to-november-2026): Each visit keeps its standard answers, cards out and in, control photos and Epicollect id; free text as written. The arrival photo is the last file the camera recorded before the visit's control photo ([D-1036](../decisions.md#the-model-and-how-it-is-reviewed)); in the two cases [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) left open, it is the card's last file when the control photos came from a phone, and the last file before the clock-correction jump otherwise ([D-1094](../decisions.md#design-points-fixed-before-the-code)). |
| FileState | available, unverified, unreadable, lost, in the recycle bin, erased, retained | [D-301](../decisions.md#phase-2-requirements-september-to-november-2026): Nobody answers from damaged media; a sequence whose medium still fails is set aside until the file is repaired; [D-302](../decisions.md#phase-2-requirements-september-to-november-2026): A medium with no copy left is marked lost with its reason; its record stays; its sequence is annotated incomplete or withdrawn. Spanish marks on screen: «Papelera», «borrado», «retener». |
| FeatureType | carcass | [D-655](../decisions.md#phase-2-requirements-september-to-november-2026): A visit's purposes are values of the deployment, sent as deploymentTags, never a survey; a carcass sets featureType and baitUse. Camtrap DP's featureType. Carcass is the one value PACHA derives; the standard's other values are copied from its schema when the code is written. |

### Primitives

The following table lists the values built from several parts:

| Primitive | Structure | Rule |
| --- | --- | --- |
| Position | latitude, longitude: Real, WGS84 decimal degrees | Latitude from −90 to 90, longitude from −180 to 180. |
| Extent | south, west, north, east: Real, WGS84 decimal degrees | south ≤ north and west ≤ east: the smallest rectangle that holds a set of positions. |

## Pairs

The following 42 entries give one pair each, the riskiest first ([D-1032](../decisions.md#the-model-and-how-it-is-reviewed)). A pair whose concepts sit in two modules appears in the module that needs the pair most, and the other module lists it at the end of its page.

### P128: EpicollectEntry and Person (A193)

```mermaid
classDiagram
    EpicollectEntry "entriesImported *" -- "importedBy 1" Person
```

- Reading: An entry is imported by one coordinator. A coordinator imports many entries.
- Decisions:
  - [D-207](../decisions.md#phase-2-requirements-september-to-november-2026): Annotator becomes Person; associations record who assigned, who trained, who imported and who accepted.
  - [D-647](../decisions.md#phase-2-requirements-september-to-november-2026): The field register is imported in bulk and grouped into deployments with their visits; each card attaches to one visit.

### P100: Locality and Station (A32)

```mermaid
classDiagram
    Locality "locality 0..1" -- "stations *" Station
```

- Reading: A locality holds many stations. A station lies in one locality, or in none until it is known; members know the locality by its number.
- Decisions:
  - [D-999](../decisions.md#phase-2-requirements-september-to-november-2026): The shared folder carries an unnamed locality number and habitat number per station; coordinators map them to names.
  - [D-627](../decisions.md#phase-2-requirements-september-to-november-2026): The held-back stations come from each locality of the scope where they can, as for habitats.

### P101: Habitat and Station (A33)

```mermaid
classDiagram
    Habitat "habitat 0..1" -- "stations *" Station
```

- Reading: A habitat holds many stations. A station lies in one habitat, or in none until a coordinator records it; members know the habitat by its number.
- Decisions:
  - [D-999](../decisions.md#phase-2-requirements-september-to-november-2026): The shared folder carries an unnamed locality number and habitat number per station; coordinators map them to names.
  - [D-627](../decisions.md#phase-2-requirements-september-to-november-2026): The held-back stations come from each locality of the scope where they can, as for habitats.

### P216: Organisation and Camera (A177)

```mermaid
classDiagram
    Organisation "organisation 1" -- "cameras *" Camera
```

- Reading: An organisation has many cameras. Each camera belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-213](../decisions.md#phase-2-requirements-september-to-november-2026): Camera, Deployment, Survey and Person may be deleted only while nothing points at them; then status retires them.

### P217: Organisation and Station (A178)

```mermaid
classDiagram
    Organisation "organisation 1" -- "stations *" Station
```

- Reading: An organisation has many stations. Each station belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-620](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA builds deployments from the register, reading cameras by owner and number and stations by name and GPS reading.

### P218: Organisation and Survey (A179)

```mermaid
classDiagram
    Organisation "organisation 1" -- "surveys *" Survey
```

- Reading: An organisation has many surveys. Each survey belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-205](../decisions.md#phase-2-requirements-september-to-november-2026): Survey is an independent concept: a campaign of deployments over one period with one design, period, area and contributors.

### P219: Organisation and Owner (A180)

```mermaid
classDiagram
    Organisation "organisation 1" -- "owners *" Owner
```

- Reading: An organisation has many owners. Each owner belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-616](../decisions.md#phase-2-requirements-september-to-november-2026): A camera has an optional owner from a list; a camera returned to its owner is withdrawn from use with that reason.

### P220: Organisation and CameraMake (A181)

```mermaid
classDiagram
    Organisation "organisation 1" -- "cameraMakes *" CameraMake
```

- Reading: An organisation has many camera makes. Each camera make belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-623](../decisions.md#phase-2-requirements-september-to-november-2026): Make and model are two lists the coordinator extends, make first; photos propose a camera's make and model.

### P221: Organisation and Purpose (A182)

```mermaid
classDiagram
    Organisation "organisation 1" -- "purposes *" Purpose
```

- Reading: An organisation has many purposes. Each purpose belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-655](../decisions.md#phase-2-requirements-september-to-november-2026): A visit's purposes are values of the deployment, sent as deploymentTags, never a survey; a carcass sets featureType and baitUse.

### P222: Organisation and Locality (A183)

```mermaid
classDiagram
    Organisation "organisation 1" -- "localities *" Locality
```

- Reading: An organisation has many localities. Each locality belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-999](../decisions.md#phase-2-requirements-september-to-november-2026): The shared folder carries an unnamed locality number and habitat number per station; coordinators map them to names.

### P223: Organisation and Habitat (A184)

```mermaid
classDiagram
    Organisation "organisation 1" -- "habitats *" Habitat
```

- Reading: An organisation has many habitats. Each habitat belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-999](../decisions.md#phase-2-requirements-september-to-november-2026): The shared folder carries an unnamed locality number and habitat number per station; coordinators map them to names.

### P112: Visit and EpicollectEntry (A192)

```mermaid
classDiagram
    Visit "visit 1" -- "entry 0..1" EpicollectEntry
```

- Reading: A visit read from the register has one Epicollect entry; a visit typed by hand has none. An entry gives one visit.
- Decisions:
  - [D-650](../decisions.md#phase-2-requirements-september-to-november-2026): Each visit keeps its standard answers, cards out and in, control photos and Epicollect id; free text as written.
  - [D-665](../decisions.md#phase-2-requirements-september-to-november-2026): Visits may be recorded by hand (revision, retrieval, swap, relocation); the placement is a deployment's first visit.

### P135: Visit and Card (A56)

```mermaid
classDiagram
    Visit "takenOutAt 0..1" -- "cardTakenOut 0..1" Card
```

- Reading: A visit takes out one card, or none, such as a placement. A card is taken out at one visit, the first after its first photo that took a card out.
- Decisions:
  - [D-651](../decisions.md#phase-2-requirements-september-to-november-2026): A card folder links to the visit that took the card out, by station and photo dates: one card per visit.
  - [D-683](../decisions.md#phase-2-requirements-september-to-november-2026): A card attaches to the first visit after its first photo that took a card out; the camera serial breaks ties.
  - [D-664](../decisions.md#phase-2-requirements-september-to-november-2026): A card's first photos are right; a later photo sets nothing until its time is confirmed; periods without work start then.

### P136: Visit and Card (A57)

```mermaid
classDiagram
    Visit "putInAt 0..1" -- "cardPutIn 0..1" Card
```

- Reading: A visit puts in one card, or none, such as a retrieval. A card is put in at one visit; that visit starts the card's period.
- Decisions:
  - [D-650](../decisions.md#phase-2-requirements-september-to-november-2026): Each visit keeps its standard answers, cards out and in, control photos and Epicollect id; free text as written.
  - [D-664](../decisions.md#phase-2-requirements-september-to-november-2026): A card's first photos are right; a later photo sets nothing until its time is confirmed; periods without work start then.

### P103: Camera and CameraEvent (A35)

```mermaid
classDiagram
    Camera "camera 1" -- "events * ordered" CameraEvent
```

- Reading: A camera has many events, in the order they happened. An event belongs to one camera.
- Kind: analysis pattern: History.
- Decisions:
  - [D-612](../decisions.md#phase-2-requirements-september-to-november-2026): The camera keeps five states and gains events; a coordinator may undo the last event, which records a correcting event.

### P110: Deployment and Visit (A42)

```mermaid
classDiagram
    Deployment "deployment 1" -- "visits * ordered" Visit
```

- Reading: A deployment has many visits, ordered by moment, starting with its placement when it has one. A visit belongs to one deployment; a swap or a relocation belongs to the one it ends.
- Decisions:
  - [D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1.
  - [D-652](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA builds deployments from their visits by five rules; a visit that breaks them is a doubt, never fixed silently.
  - [D-665](../decisions.md#phase-2-requirements-september-to-november-2026): Visits may be recorded by hand (revision, retrieval, swap, relocation); the placement is a deployment's first visit.

### P97: Camera and Deployment (A1)

```mermaid
classDiagram
    Camera "camera 1" -- "deployments *" Deployment
```

- Reading: A camera has many deployments, or none yet. A deployment has one camera.
- Decisions:
  - [D-198](../decisions.md#phase-2-requirements-september-to-november-2026): A deployment is one camera at one location for one continuous period; a stop and restart make two, tied by deploymentGroups.

### P99: Station and Deployment (A31)

```mermaid
classDiagram
    Station "station 1" -- "deployments *" Deployment
```

- Reading: A station has many deployments over time, one or two at once. A deployment stands at one station.
- Decisions:
  - [D-620](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA builds deployments from the register, reading cameras by owner and number and stations by name and GPS reading.
  - [D-395](../decisions.md#phase-2-requirements-september-to-november-2026): A lost camera's deployment ends on the last date verified working; effort counts per station, never doubled for two cameras.
  - [D-556](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA draws a version's held-back stations at random with checks; nobody moves them; the version records the order drawn.

### P102: Deployment and itself (A34)

```mermaid
classDiagram
    Deployment "previous 0..1" -- "next 0..1" Deployment
```

- Reading: A deployment may have one deployment after it at the station, such as the new camera's after a swap. A deployment may have one deployment before it at the station; the chain is the station's deployment group.
- Decisions:
  - [D-613](../decisions.md#phase-2-requirements-september-to-november-2026): A camera replaced at its station ends its deployment; the new camera's deployment starts in the station's deployment group.
  - [D-669](../decisions.md#phase-2-requirements-september-to-november-2026): A camera found off and left in place keeps its deployment; a theft, loss or retrieval starts a new one.
  - [D-979](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA proposes as previous deployment the station's one that ended last, of the same camera when the station holds two.
  - [D-763](../decisions.md#phase-2-requirements-september-to-november-2026): The export splits a deployment around the nights of a lost or unreadable card, tied by the station's deployment group.

### P107: CameraMake and CameraModel (A39)

```mermaid
classDiagram
    CameraMake "cameraMake 1" -- "models *" CameraModel
```

- Reading: A make has many models. A model belongs to one make, chosen first.
- Decisions:
  - [D-623](../decisions.md#phase-2-requirements-september-to-november-2026): Make and model are two lists the coordinator extends, make first; photos propose a camera's make and model.

### P109: Camera and CameraSpelling (A41)

```mermaid
classDiagram
    Camera "camera 1" -- "spellings *" CameraSpelling
```

- Reading: A camera has many spellings in the register. A spelling names one camera.
- Decisions:
  - [D-620](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA builds deployments from the register, reading cameras by owner and number and stations by name and GPS reading.

### P111: Visit and Deployment (A191)

```mermaid
classDiagram
    Visit "startingVisit 0..1" -- "deploymentStarted 0..1" Deployment
```

- Reading: A swap or a relocation visit starts one deployment: the incoming camera's, or the camera's at its new point. A deployment names the swap or relocation visit that started it, or none.
- Decisions:
  - [D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1.
  - [D-613](../decisions.md#phase-2-requirements-september-to-november-2026): A camera replaced at its station ends its deployment; the new camera's deployment starts in the station's deployment group.

### P113: Camera and Visit (A43)

```mermaid
classDiagram
    Camera "camera 1" -- "visits *" Visit
```

- Reading: A camera has many visits. A visit finds one camera.
- Derivation: `self.deployment.camera (context Visit)`
- Kind: derived association.
- Decisions:
  - [D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1.

### P115: Deployment and PeriodWithoutWork (A45)

```mermaid
classDiagram
    Deployment "deployment 1" -- "periodsWithoutWork *" PeriodWithoutWork
```

- Reading: A deployment has many periods without work, or none. A period without work lies inside one deployment.
- Decisions:
  - [D-648](../decisions.md#phase-2-requirements-september-to-november-2026): A camera found off at a revision and left at the station keeps one deployment with a period without work.
  - [D-667](../decisions.md#phase-2-requirements-september-to-november-2026): A period without work outside its deployment or overlapping another is refused; one covering media is warned of and kept.

### P118: Purpose and Deployment (A194)

```mermaid
classDiagram
    Purpose "purposes *" -- "deployments *" Deployment
```

- Reading: A purpose is marked on many deployments. A deployment has the purposes its visits mark, sent as Camtrap DP deploymentTags.
- Derivation: `self.visits.purposes (context Deployment)`
- Kind: derived association.
- Decisions:
  - [D-655](../decisions.md#phase-2-requirements-september-to-november-2026): A visit's purposes are values of the deployment, sent as deploymentTags, never a survey; a carcass sets featureType and baitUse.

### P119: Visit and Carcass (A48)

```mermaid
classDiagram
    Visit "visit 1" -- "carcass 0..1" Carcass
```

- Reading: A visit records one carcass, or none. A carcass belongs to one visit.
- Decisions:
  - [D-655](../decisions.md#phase-2-requirements-september-to-november-2026): A visit's purposes are values of the deployment, sent as deploymentTags, never a survey; a carcass sets featureType and baitUse.
  - [D-650](../decisions.md#phase-2-requirements-september-to-november-2026): Each visit keeps its standard answers, cards out and in, control photos and Epicollect id; free text as written.

### P120: Visit and ControlPhoto (A49)

```mermaid
classDiagram
    Visit "visit 1" -- "controlPhotos *" ControlPhoto
```

- Reading: A visit keeps its control photos: the two of its entry, those picked from the card and its arrival photo once a coordinator confirms it. A control photo belongs to one visit.
- Decisions:
  - [D-650](../decisions.md#phase-2-requirements-september-to-november-2026): Each visit keeps its standard answers, cards out and in, control photos and Epicollect id; free text as written.
  - [D-911](../decisions.md#phase-2-requirements-september-to-november-2026): Import compares each visit's two control photos with its typed time and flags only the visits that disagree.
  - [D-1036](../decisions.md#the-model-and-how-it-is-reviewed): A visit may say that its clock was wrong and what it showed; otherwise the arrival photo measures the clock's error.
  - [D-1086](../decisions.md#design-points-fixed-before-the-code): «Control photo» is the term; TimeCheckPhoto becomes ControlPhoto and TimeCheckSource becomes ControlPhotoSource.

### P121: Visit and KeptAnswer (A51)

```mermaid
classDiagram
    Visit "visit 1" -- "keptAnswers *" KeptAnswer
```

- Reading: A visit keeps many answers as written. A kept answer belongs to one visit.
- Decisions:
  - [D-650](../decisions.md#phase-2-requirements-september-to-november-2026): Each visit keeps its standard answers, cards out and in, control photos and Epicollect id; free text as written.

### P122: Survey and Contributor (A52)

```mermaid
classDiagram
    Survey "survey 1" -- "contributors *" Contributor
```

- Reading: A survey credits many contributors. A contributor is credited in one survey.
- Decisions:
  - [D-607](../decisions.md#phase-2-requirements-september-to-november-2026): A survey's area is derived from its deployments' places; contributors are members chosen or people and institutions typed.
  - [D-762](../decisions.md#phase-2-requirements-september-to-november-2026): A package carries each contributor's name and role, never an e-mail.

### P129: CardMedium and ControlPhoto (A50)

```mermaid
classDiagram
    CardMedium "medium 0..1" -- "controlPhoto 0..1" ControlPhoto
```

- Reading: A card medium may serve as one control photo: a medium marked camera setup, or the arrival photo of a visit. A control photo is one card medium, or a photo from the visit entry.
- Decisions:
  - [D-389](../decisions.md#phase-2-requirements-september-to-november-2026): Clock errors are corrected only at import, from the control photos taken at installation, revisions and retrieval.
  - [D-421](../decisions.md#phase-2-requirements-september-to-november-2026): No observation type beyond Camtrap DP's four; media showing the team at the camera get the mark camera setup.
  - [D-1036](../decisions.md#the-model-and-how-it-is-reviewed): A visit may say that its clock was wrong and what it showed; otherwise the arrival photo measures the clock's error.
  - [D-1086](../decisions.md#design-points-fixed-before-the-code): «Control photo» is the term; TimeCheckPhoto becomes ControlPhoto and TimeCheckSource becomes ControlPhotoSource.

### P98: Survey and Deployment (A2)

```mermaid
classDiagram
    Survey "surveys *" -- "deployments *" Deployment
```

- Reading: A survey has many deployments. A deployment belongs to several surveys, or to none; each survey counts only the nights inside its own period.
- Decisions:
  - [D-609](../decisions.md#phase-2-requirements-september-to-november-2026): A deployment may belong to several surveys; each survey counts only the nights inside its own period.
  - [D-611](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator adds deployments to a survey by a date range or by picking them from the list with its filters.
  - [D-761](../decisions.md#phase-2-requirements-september-to-november-2026): A package may cover one survey, several or all, or some deployments; each deployment goes once.

### P104: CameraEvent and itself (A36)

```mermaid
classDiagram
    CameraEvent "corrected 0..1" -- "correctedBy 0..1" CameraEvent
```

- Reading: A correction undoes one earlier event. An event is undone by at most one correction; the history keeps both.
- Decisions:
  - [D-612](../decisions.md#phase-2-requirements-september-to-november-2026): The camera keeps five states and gains events; a coordinator may undo the last event, which records a correcting event.
  - [D-624](../decisions.md#phase-2-requirements-september-to-november-2026): Undoing an event that ended a deployment reopens that deployment; an undo cannot itself be undone.
  - [D-626](../decisions.md#phase-2-requirements-september-to-november-2026): When an undo is refused, the retrieval's result may be changed instead; the history keeps both.

### P105: CameraMake and Camera (A37)

```mermaid
classDiagram
    CameraMake "cameraMake 0..1" -- "cameras *" Camera
```

- Reading: A make has many cameras. A camera has one make, or none until known.
- Kind: analysis pattern: Specification class.
- Decisions:
  - [D-615](../decisions.md#phase-2-requirements-september-to-november-2026): A camera's make and model are optional, filled when known.
  - [D-623](../decisions.md#phase-2-requirements-september-to-november-2026): Make and model are two lists the coordinator extends, make first; photos propose a camera's make and model.

### P106: CameraModel and Camera (A38)

```mermaid
classDiagram
    CameraModel "cameraModel 0..1" -- "cameras *" Camera
```

- Reading: A model has many cameras. A camera has one model, or none until known.
- Kind: analysis pattern: Specification class.
- Decisions:
  - [D-615](../decisions.md#phase-2-requirements-september-to-november-2026): A camera's make and model are optional, filled when known.
  - [D-623](../decisions.md#phase-2-requirements-september-to-november-2026): Make and model are two lists the coordinator extends, make first; photos propose a camera's make and model.

### P108: Owner and Camera (A40)

```mermaid
classDiagram
    Owner "owner 0..1" -- "cameras *" Camera
```

- Reading: An owner has many cameras. A camera has one owner, or none recorded.
- Decisions:
  - [D-616](../decisions.md#phase-2-requirements-september-to-november-2026): A camera has an optional owner from a list; a camera returned to its owner is withdrawn from use with that reason.
  - [D-789](../decisions.md#phase-2-requirements-september-to-november-2026): A register camera whose identifier belongs to a deleted camera of the same owner proposes restoring that camera.

### P114: Camera and Visit (A44)

```mermaid
classDiagram
    Camera "broughtIn 0..1" -- "visitsBringingIt *" Visit
```

- Reading: A camera is brought in by many swap visits over time. A swap visit brings in one camera; other visits bring none.
- Derivation: `self.deploymentStarted.camera when self.action = VisitAction::swap (context Visit)`
- Kind: derived association.
- Decisions:
  - [D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1.
  - [D-613](../decisions.md#phase-2-requirements-september-to-november-2026): A camera replaced at its station ends its deployment; the new camera's deployment starts in the station's deployment group.

### P116: Visit and PeriodWithoutWork (A46)

```mermaid
classDiagram
    Visit "foundAt 0..1" -- "periodFound 0..1" PeriodWithoutWork
```

- Reading: A visit that finds the camera off ends one period without work. A period without work ends at the visit that found it, or at none when recorded by hand.
- Decisions:
  - [D-648](../decisions.md#phase-2-requirements-september-to-november-2026): A camera found off at a revision and left at the station keeps one deployment with a period without work.
  - [D-666](../decisions.md#phase-2-requirements-september-to-november-2026): A retrieval that finds the camera off ends the deployment and adds a period without work from the last known working moment.
  - [D-784](../decisions.md#phase-2-requirements-september-to-november-2026): Correcting a retrieval's result adds or removes the period without work a failed retrieval added.

### P117: Purpose and Visit (A47)

```mermaid
classDiagram
    Purpose "purposes *" -- "visits *" Visit
```

- Reading: A purpose is given by many visits. A visit has several purposes, or none.
- Decisions:
  - [D-655](../decisions.md#phase-2-requirements-september-to-november-2026): A visit's purposes are values of the deployment, sent as deploymentTags, never a survey; a carcass sets featureType and baitUse.

### P255: Visit and CameraEvent (A252)

```mermaid
classDiagram
    Visit "visit 0..1" -- "event 0..1" CameraEvent
```

- Reading: A retrieval, a swap or a visit that does not find the camera gives one camera event. An event recorded in «Cámaras» has no visit.
- Decisions:
  - [D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1.

### P256: CameraEvent and Deployment (A253)

```mermaid
classDiagram
    CameraEvent "endingEvent 0..1" -- "deploymentEnded 0..1" Deployment
```

- Reading: An event that ends a deployment names it: a retrieval, which a swap also gives for the camera it takes out, or a camera not found, lost or stolen. A deployment is ended by one event, or by a relocation visit.
- Decisions:
  - [D-649](../decisions.md#phase-2-requirements-september-to-november-2026): The Visit is a concept: one field-team visit to a deployment; Visit-Deployment many:1, Visit-Camera many:1, swap camera many:0..1.

### P257: Organisation and MemoryCard (A254)

```mermaid
classDiagram
    Organisation "organisation 1" -- "memoryCards *" MemoryCard
```

- Reading: An organisation has many memory cards. A memory card belongs to one organisation.
- Decisions:
  - [D-657](../decisions.md#phase-2-requirements-september-to-november-2026): The five typed questions of the Epicollect form become lists of PACHA: its cameras, its stations and a card list built once for the coordinator to check and keep.

### P258: MemoryCard and Card (A255)

```mermaid
classDiagram
    MemoryCard "memoryCard 0..1" -- "stays *" Card
```

- Reading: A memory card serves many stays in cameras over time. A card names the memory card it is, when the register typed its id.
- Decisions:
  - [D-657](../decisions.md#phase-2-requirements-september-to-november-2026): The five typed questions of the Epicollect form become lists of PACHA: its cameras, its stations and a card list built once for the coordinator to check and keep.

## Pairs reviewed in another module

The following table lists the pairs that reach this module and appear on another page:

| Pair | Concepts | Reviewed in |
| --- | --- | --- |
| P163 | Survey - Batch (A109) | [Annotation](annotation.md#p163-survey-and-batch-a109) |
| P130 | Person - Contributor (A53) | [Synchronisation and membership](synchronisation-and-membership.md#p130-person-and-contributor-a53) |
| P231 | Station - HeldMedium (A228) | [Models and datasets](models-and-datasets.md#p231-station-and-heldmedium-a228) |
| P214 | DatasetVersion - Survey (A173) | [Models and datasets](models-and-datasets.md#p214-datasetversion-and-survey-a173) |
| P211 | DatasetVersion - Station (A170) | [Models and datasets](models-and-datasets.md#p211-datasetversion-and-station-a170) |
| P183 | InferenceRun - Deployment (A137) | [Models and datasets](models-and-datasets.md#p183-inferencerun-and-deployment-a137) |
| P184 | InferenceRun - Survey (A138) | [Models and datasets](models-and-datasets.md#p184-inferencerun-and-survey-a138) |
| P205 | RetrainingScope - Survey (A164) | [Models and datasets](models-and-datasets.md#p205-retrainingscope-and-survey-a164) |
| P206 | RetrainingScope - Deployment (A165) | [Models and datasets](models-and-datasets.md#p206-retrainingscope-and-deployment-a165) |
| P179 | Model - Station (A212) | [Models and datasets](models-and-datasets.md#p179-model-and-station-a212) |
| P209 | DatasetVersion - Deployment (A24) | [Models and datasets](models-and-datasets.md#p209-datasetversion-and-deployment-a24) |
| P248 | DatasetVersion - Deployment (A245) | [Models and datasets](models-and-datasets.md#p248-datasetversion-and-deployment-a245) |
| P250 | HeldMedium - Survey (A247) | [Models and datasets](models-and-datasets.md#p250-heldmedium-and-survey-a247) |
| P131 | Deployment - CardMedium (A4) | [Media](media.md#p131-deployment-and-cardmedium-a4) |
| P133 | Deployment - Card (A54) | [Media](media.md#p133-deployment-and-card-a54) |
| P215 | Survey - PublishedPackage (A175) | [Publication and analysis](publication-and-analysis.md#p215-survey-and-publishedpackage-a175) |
