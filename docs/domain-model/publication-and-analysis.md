<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Publication and analysis (BC6)

## Overview

This page holds the one concept of Publication and analysis (BC6), PublishedPackage, its rules and its two pairs. The module reads the whole corpus at a chosen evidence level, computes the survey figures on screen and publishes packages in Camtrap DP and tables for camtrapR. The module is a set of transaction scripts over DuckDB, because each export or figure is one procedure that reads the other modules' read models and writes a file or a screen ([D-1050](../decisions.md#technology-of-the-modules), [D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)).

The module never stores observations as records: each computer derives them with the consensus rule, and each export carries a signed record of the rule version and the record files it used ([D-587](../decisions.md#records-and-trust), [D-1097](../decisions.md#design-points-fixed-before-the-code)). Exact places stay hidden from everyone who is not a coordinator, and media that show people stay out of anything published ([D-354](../decisions.md#privacy-and-storage), [D-352](../decisions.md#privacy-and-storage)).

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
| transaction script | A pattern of business logic with one procedure for each operation. | Publication and analysis exports a package as one procedure that reads the other modules' read models and writes the files ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Camtrap DP | The Camera Trap Data Package, the standard for exchanging camera-trap data, which PACHA adopts as its published language ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](../decisions.md#phase-11-the-business-model-august-to-september-2026)). | A package holds the deployments, media and observations tables with a package descriptor. |
| evidence level | What a dataset version, an analysis or an export requires of its observations: Final fields only, those plus expert answers, every human answer, or models only. | A survey report at the level «Solo modelos» can count a card before any annotator has answered it ([D-988](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| sensitive species | A species whose stations everyone but coordinators sees at about 11 km instead of about 1 km ([D-946](../decisions.md#phase-2-requirements-september-to-november-2026), [D-354](../decisions.md#privacy-and-storage)). | A coordinator lists a vulnerable species as sensitive. |
| generalised position | A position rounded to about 1 km, or to about 11 km at a protected station. Everyone who is not a coordinator sees places only this way (QA-0). | A protected station appears at about 11 km, and any other station at about 1 km. |
| trap-night | One camera working for one night, the unit of sampling effort. | A camera that works for 30 nights gives 30 trap-nights. |
| sampling effort | How much looking was done, measured in trap-nights. | A survey of 10 cameras that worked 30 nights each has 300 trap-nights. |
| detection rate | Independent detections per 100 trap-nights, pooled over a survey. A detection rate is descriptive and never an estimate of abundance (UC-23). | 12 independent detections in 400 trap-nights give a rate of 3 per 100 trap-nights. |
| exported report | A report that an expert exports to share it: a PDF to read and a spreadsheet to reuse, stamped with its date, survey, evidence level and methods ([D-857](../decisions.md#phase-2-requirements-september-to-november-2026)). | An exported report never changes after it is saved. |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](../decisions.md#technology-of-the-modules)). |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid with its aggregates as units, Media's a diamond of integration tests over real folders, and those of Publication and analysis a reversed pyramid that exports a package and validates it (QA-7). |
| layered architecture | An architecture that stacks the code in layers, such as presentation, business logic and data access, each layer calling only the one below it. | The Field register puts a service layer between its screens and its active records, and the Desktop shell uses three layers. |
| DuckDB | An embedded database engine for analytical queries ([D-1050](../decisions.md#technology-of-the-modules)). It cannot open the modules' locked files, so it queries copies of their rows in its memory ([ADR-0045](../adr/0045-lock-the-local-files-with-sqlcipher.md)). | An export copies the deployments, media and field values of its scope into DuckDB's memory and joins them there. |
| frictionless | The library that checks a data package against its standard. | frictionless validate checks each Camtrap DP package before it is published (QA-7). |
| camtrapR | An R package for camera-trap analysis, whose record and camera tables PACHA exports. | An organisation's R script reads the camera table with its problem periods. |

## What the module is

The following table gives the module's type and the patterns for its logic, architecture and tests, which Learning Domain-Driven Design, Ch. 10, picks for it:

| Property | Value |
| --- | --- |
| Type | supporting module |
| Business logic | Transaction script |
| Architecture | Minimal layered architecture (three layers) |
| Tests | Reversed testing pyramid |
| Concepts in the model | 1 |
| Pairs reviewed here | 2 |

The module reads the data of other modules only through read-only views in the shared kernel, and the import checker refuses any other read ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what it reads:

| Module | Concepts read |
| --- | --- |
| BC1 Annotation | FieldOfASequence, Observation, BehaviourSpan, BoundingBox, Track, ObservationField, FieldValue, Species, SpeciesConsensusSetting, ConsensusRule, Individual, NotPublicMark |
| BC5 Media | Media, Sequence, Card |
| BC4 Field register | Deployment, Station, Survey, Contributor, PeriodWithoutWork, Camera, Locality, Habitat |
| BC3 Models and datasets | Model, AcceptedCategory, InferenceRun |
| BC2 Synchronisation and membership | Organisation, Person, RoleGrant |

## Concepts

The following table lists the concept of the module. Kind says whether a concept is independent, which makes sense alone, or dependent, which needs a partner named when it is created:

### Datasets and export

| Concept | Kind | What it is |
| --- | --- | --- |
| PublishedPackage (C78) | dependent | One Camtrap DP package published from PACHA, kept for its version number, the package it is a new version of and the observation fields it carries as observation tags. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| PublishedPackage | versionNumber | String, 1 | - |
| PublishedPackage | title | String, 1 | - |
| PublishedPackage | samplingDesign | SamplingDesign, 1 | - |

## Kept outside the conceptual model

The module also keeps the following items, which the model leaves out:

| Item | Why the model leaves it out |
| --- | --- |
| Named view | S14: Interface state, such as a saved filter. The module keeps each kept view as a record in its own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Analysis result | S7: A value computed from others is a derived attribute, not a thing, and a saved report is a file that never changes ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Release record | S9: The signed record that each export carries, with the rule version and the record files it used, is the «release record» ([D-587](../decisions.md#records-and-trust), [D-1097](../decisions.md#design-points-fixed-before-the-code)). The record is storage and communication, so the model leaves it out. |

## Rules

The module guards the following rules:

- Every package meant for publication, and every public view, leaves out media showing people (BC-6, [D-352](../decisions.md#privacy-and-storage)).
- Every output for non-coordinators generalises the places of sensitive species to about 11 km and other places to about 1 km (QA-0, [D-354](../decisions.md#privacy-and-storage)).
- A Camtrap DP package validates against Camtrap DP 1.0.2 with zero errors under frictionless validate (QA-7).
- Every export carries a signed record of the rule version and the record files it used ([D-587](../decisions.md#records-and-trust), TC-12).
- Figures are computed when asked and never stored, and a saved report never changes ([D-204](../decisions.md#phase-2-requirements-september-to-november-2026), [D-792](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A detection rate is the number of independent detections of a species per 100 trap-nights. PACHA computes it over a whole survey, never per deployment, with a bootstrap interval: the range that holds 95% of the rates obtained when the stations are redrawn at random many times ([D-313](../decisions.md#phase-2-requirements-september-to-november-2026), IFR-9).

## Pairs

The following 2 entries give one pair each, the riskiest first ([D-1032](../decisions.md#the-model-and-how-it-is-reviewed)). A pair whose concepts sit in two modules appears in the module that needs the pair most, and the other module lists it at the end of its page.

### P215: Survey and PublishedPackage (A175)

```mermaid
classDiagram
    Survey "surveys 1..*" -- "publishedPackages *" PublishedPackage
```

- Reading: A package covers one survey or several of one design. A survey goes into many packages.
- Decisions:
  - [D-761](../decisions.md#phase-2-requirements-september-to-november-2026): A package may cover one survey, several or all, or some deployments; each deployment goes once.
  - [D-766](../decisions.md#phase-2-requirements-september-to-november-2026): Camtrap DP holds one sampling design per package; surveys of different designs give one package each.

### P127: PublishedPackage and itself (A176)

```mermaid
classDiagram
    PublishedPackage "newVersionOf 0..1" -- "newerVersions *" PublishedPackage
```

- Reading: A package may be a new version of one earlier package. A package may have several newer versions.
- Decisions:
  - [D-766](../decisions.md#phase-2-requirements-september-to-november-2026): Camtrap DP holds one sampling design per package; surveys of different designs give one package each.

## Pairs reviewed in another module

The following table lists the pairs that reach this module and appear on another page:

| Pair | Concepts | Reviewed in |
| --- | --- | --- |
| P232 | ObservationField - PublishedPackage (A229) | [Annotation](annotation.md#p232-observationfield-and-publishedpackage-a229) |
