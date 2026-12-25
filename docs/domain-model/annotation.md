<!-- markdownlint-disable MD013 -- tables, diagrams and one-line paragraphs cannot wrap at 80 characters -->

# Annotation (BC1)

## Overview

This page holds the 53 concepts of Annotation (BC1), its rules and one entry for each of its 118 pairs. Annotation turns the media of a season into Final observation fields. The module shares sequences out as batches and assignments, collects answers, runs review, escalation and conversation, and keeps the observation fields, the species list and the catalogue of individuals. The module is an event-sourced domain model with CQRS, because every answer stays in an audit log and each field's state is derived by replaying answers in stamped order ([D-1050](../decisions.md#technology-of-the-modules), [D-235](../decisions.md#phase-2-requirements-september-to-november-2026), [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). The consensus vote runs in Rust, so the rule exists once ([D-1046](../decisions.md#technology-of-the-modules)).

An audit against the book decided three rulings that shape the pairs ([D-1035](../decisions.md#the-model-and-how-it-is-reviewed)). Observation is abstract over Answer and Proposal, because the two kinds share few facts and an answer never becomes a proposal (R1, G8). A batch's survey is derived, because one batch can hold sequences of two surveys or of none (R2, A109). A species may have no species group, so that link stays optional (R3). Annotation's subscriber creates the default consensus rule and observation fields of a new organisation from its founding record and keeps their links, A113 and A186 ([D-1098](../decisions.md#design-points-fixed-before-the-code)).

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
| abstract class | A class with no object of its own, because each of its objects belongs to a specific class. | Observation is abstract: each observation is an answer or a proposal (G8). |
| association class | An association that has attributes of its own. | ShownField is the association class of A91: it records when a coordinator shows the answers of a field of a sequence. |
| derived association | An association that PACHA computes from links it already holds and never records. Its pair entry gives its kind and its rule. | A batch's /survey is the one survey that holds every sequence of the batch, or none (A109). |
| qualifier | A key at one end of an association that picks one object among the many linked there. | In A167 a number picks at most one dataset version of a line of versions, counting from v1. |
| analysis pattern | A proven arrangement of classes for a modelling problem that recurs. | A person's status follows the Temporal pattern and keeps each change with its arrival. |
| state machine | The states that an object passes through and the events that move it from one state to another. | A camera moves from Registered to Deployed when its deployment is saved (UC-13). |
| enumeration | A type whose values form a closed list. | DeploymentState holds the four states of a deployment: Active, Ended, Ingested and Archived. |
| primitive | A value built from several parts under a rule of its own, used as the type of an attribute. | Position is a primitive: a latitude and a longitude in WGS84 decimal degrees. |
| record | A signed entry that states one act and never changes. A change is a newer record that supersedes it ([D-265](../decisions.md#records-and-trust)). | When an annotator answers a field, PACHA writes an Answer record in an envelope of eight fields ([D-580](../decisions.md#records-and-trust)). |
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers with the consensus rule ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](../decisions.md#technology-of-the-modules)). |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes to the record files and answers queries from SQLite read models rebuilt from them ([D-265](../decisions.md#records-and-trust), [D-1050](../decisions.md#technology-of-the-modules)). |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them ([D-1038](../decisions.md#technology-of-the-modules), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| observation | One classification: what was seen, by whom or by what, when and with what certainty. An observation is a person's answer or a model's proposal. | An annotator's answer «tapir» for one sequence is saved as an observation. |
| answer | What one person records for one observation field of a sequence: a value, not visible or unknown. An answer stays hidden from the other voters until the field is Final. | An annotator answers «macho» for the sex field of one sequence. |
| proposal | An observation that a model made and that no person has yet accepted, corrected or rejected. | On Annotate batch the annotator confirms a proposal, corrects it, overrides it by marking it blank, or adds an annotation ([D-037](../decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| observation field | Something an observation records about the animals it describes, such as the species, the sex or the behaviour, with the values it may take. Each organisation defines its own fields. | Species and behaviour are observation fields, and the count is a field fixed by PACHA. |
| field of a sequence | One question that a batch asks about a sequence, such as its species or its count. The consensus rule turns its answers into its state ([D-269](../decisions.md#consensus-and-review)). | A sequence is complete when every field its batch asks for is Final, answered not visible, or closed by an expert as not decidable. |
| consensus rule | The weighted vote on the answers to a field. The field becomes Final when its leading option leads far enough and at least three people agree ([D-272](../decisions.md#consensus-and-review), [D-990](../decisions.md#phase-2-requirements-september-to-november-2026)). | Its defaults give an annotator a reliability of 0.80 and an expert 0.97, with a target of 0.95 ([D-291](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Final | The state of a field of a sequence once the consensus rule is met for it. A sequence never becomes Final: it becomes complete. | One annotator and one expert agree on «tapir», the expert counting as two people, and the species field becomes Final. |
| batch | A set of whole sequences, or in a review batch a set of doubtful fields, prepared for distribution. The word means a batch of work and nothing else. | A coordinator cuts annotation batches by card, by station or at random ([D-489](../decisions.md#phase-2-requirements-september-to-november-2026), [D-491](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| assignment | A piece of work given to one person: a batch to work, or the fields of a sequence that an expert escalates ([D-174](../decisions.md#phase-2-requirements-september-to-november-2026)). An assignment is the thing that closes. | A coordinator assigns a batch to an annotator, and the assignment closes when she hands it back, a coordinator replaces her or cancels it. |
| escalation | The act by which a person sends a sequence or a field she cannot decide to an expert, with a comment. | An expert may escalate a field back to the person who escalated it to her, after a warning that shows its history ([D-973](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| calibration | The record that sets each person's reliability per species group and field, and each model's precision per category, learned from the fields an expert confirmed. A coordinator accepts it and signs it (UC-47). | After a calibration, an annotator's reliability for rodents can differ from the default 0.80. |
| reliability | The probability that a person's answer is right: 0.80 for an annotator and 0.97 for an expert or a specialist until a calibration learns each person's own value ([D-714](../decisions.md#phase-2-requirements-september-to-november-2026), [D-722](../decisions.md#phase-2-requirements-september-to-november-2026)). | An answer of reliability 0.80 adds 1.39 points to its value in the vote. |
| review queue | The pool of doubtful fields. Coordinators cut review batches from it ([D-343](../decisions.md#phase-2-requirements-september-to-november-2026)). | A Final field drawn for the random check waits in the queue with that reason ([D-734](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| individual | One animal recognised by its natural marks, recorded in the catalogue of individuals with a code and reference photos of each flank. | A bear recognised by its chest marks has a code and a photo of each flank. |
| track | One animal, person or vehicle in a sequence: its boxes across the photos and frames of the clip. A track may have gaps. | Two tapirs in one sequence are two tracks. |
| weighted median | The middle value once each value counts by its weight. Each box of an animal weighs by its author's points in the vote ([D-687](../decisions.md#phase-2-requirements-september-to-november-2026)). | Three annotators draw a box for one animal, and the box takes the weighted median of each side. |
| random check | A sequence that PACHA draws at random among those with Final fields, 10% by default, for an expert to answer every Final field of it blind ([D-935](../decisions.md#phase-2-requirements-september-to-november-2026)). | A Final sequence drawn by the check goes to the review queue with the reason «Comprobación al azar». |
| evidence level | What a dataset version, an analysis or an export requires of its observations: Final fields only, those plus expert answers, every human answer, or models only. | A survey report at the level «Solo modelos» can count a card before any annotator has answered it ([D-988](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| shared kernel | A small model that several modules build against together, kept to what crosses their boundaries. | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](../decisions.md#technology-of-the-modules)). |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid with its aggregates as units, Media's a diamond of integration tests over real folders, and those of Publication and analysis a reversed pyramid that exports a package and validates it (QA-7). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | Models and datasets is a domain model: a dataset version's draw, an acceptance against its targets and a run's states are its units. |

## What the module is

The following table gives the module's type and the patterns for its logic, architecture and tests, which Learning Domain-Driven Design, Ch. 10, picks for it:

| Property | Value |
| --- | --- |
| Type | core module |
| Business logic | Event-sourced domain model |
| Architecture | CQRS |
| Tests | Testing pyramid |
| Concepts in the model | 53 |
| Pairs reviewed here | 118 |

The module reads the data of other modules only through read-only views in the shared kernel, and the import checker refuses any other read ([D-1038](../decisions.md#technology-of-the-modules)). The following table lists what it reads:

| Module | Concepts read |
| --- | --- |
| BC2 Synchronisation and membership | Organisation, Person, RoleGrant |
| BC5 Media | Sequence, Media, Card |
| BC3 Models and datasets | Model, Detector, Classifier, InferenceRun, ModelUse, AcceptedCategory |
| BC4 Field register | Survey, Deployment, Station, Camera |

## Concepts

The following tables list the 53 concepts of the module by area of the model. Kind says whether a concept is independent, which makes sense alone, or dependent, which needs a partner named when it is created. Abstract marks a class with no object of its own, and history marks a concept that keeps its past versions:

### Media and sequences

| Concept | Kind | What it is |
| --- | --- | --- |
| Track (C37) | dependent | One animal, person or vehicle in a sequence: its boxes across the photos and the frames of the clip. |
| BoundingBox (C11) | dependent | An axis-aligned rectangle that locates one animal, person or vehicle on one medium, relative to its width and height. It belongs to the observation, answer or proposal, with which its author drew or fixed it on a field answered per animal. |
| NotPublicMark (C38) | dependent | The mark «no público» on one medium, which keeps the file out of published packages. An answer or proposal that holds a person or a vehicle sets it, as does the detector's check of a photo brought from outside. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| Track | number | Integer, 1 | - |
| Track | kind | TrackKind, 1 | Derived: The value of the track's «Tipo de observación» field: its Final value, or, while that field is not Final, the value of the proposal or the answer that created the track. |
| Track | origin | TrackOrigin, 1 | - |
| BoundingBox | box | Box, 1 | - |
| BoundingBox | kind | BoxKind, 1 | - |
| BoundingBox | score | Real, 0..1 | - |
| BoundingBox | instant | Duration, 0..1 | - |
| NotPublicMark | lifted | Boolean, 1 | Derived: True once a coordinator lifted it by a signed lift, which the mark keeps as liftedBy; a later answer or proposal that holds a person or a vehicle sets a new mark ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). derive: self.liftedBy->notEmpty() |

### Observation fields, species and individuals

| Concept | Kind | What it is |
| --- | --- | --- |
| ObservationField (C41) | independent, history | Something an observation records about the animals it describes, such as the species, the sex or the behaviour, with the values it may take. |
| NumberField (C106) | independent | An observation field answered with a number, such as «Cuántos» or «Largo de la cola» in centimetres. |
| FieldValue (C42) | dependent, history | One value a list field may take, such as «Macho» for the sex or «Come» for «Qué hace». |
| Species (C43) | dependent | A value of the species field: one taxon of the organisation's species list, such as Tapirus pinchaque, with its rank and its class, order and family. |
| TaxonomicGroup (C80) | independent | A class, order or family of the organisation's species list, such as Mammalia, Carnivora or Felidae; experts and specialists take their specialties from these groups. |
| SpeciesGroup (C44) | independent | A group of the organisation's species that the consensus rule treats together, such as small rodents, with an accepted rank in each rule version. |
| ThreatCategoryProposal (C45) | dependent | A threat category proposed for one species in the species table, which a coordinator accepts or rejects. |
| Individual (C46) | dependent, history | One animal recognised by its natural marks, such as a bear by its chest, kept in the catalogue with a code and reference photos. |
| Characteristic (C47) | dependent, history | A mark or trait on the list kept for a species that helps tell individuals apart, such as a torn ear edge. |
| ReferencePhoto (C48) | dependent | A photo of one flank of an individual, kept in the catalogue to recognise it. |
| Merge (C49) | dependent | The joining of two individual records found to be one animal; undoing it brings both codes back and keeps the merge in the history. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| ObservationField | name | MultilingualText, 1 | - |
| ObservationField | description | MultilingualText, 0..1 | - |
| ObservationField | kind | FieldKind, 1 | - |
| ObservationField | severalValues | Boolean, 1 | Initial value false. |
| ObservationField | answerGranularity | AnswerGranularity, 1 | - |
| ObservationField | levelOfMeasurement | LevelOfMeasurement, 1 | Initial value by kind. |
| ObservationField | fixed | Boolean, 1 | Initial value false. |
| ObservationField | retired | Boolean, 1 | Initial value false. |
| ObservationField | readers | FieldReaders, 1 | Initial value every member. |
| ObservationField | modelOn | Boolean, 1 | Initial value false. |
| ObservationField | camtrapColumn | String, 0..1 | - |
| ObservationField | hasStandardColumn | Boolean, 1 | Derived: True when Camtrap DP has a column for it; otherwise it travels as observation tags. derive: self.camtrapColumn->notEmpty() |
| NumberField | unit | String, 1 | - |
| FieldValue | name | MultilingualText, 1 | - |
| FieldValue | definition | MultilingualText, 0..1 | - |
| FieldValue | shownFirst | Boolean, 1 | Initial value false. |
| FieldValue | camtrapTerm | String, 0..1 | - |
| FieldValue | addedAt | DateTime, 1 | - |
| FieldValue | retired | Boolean, 1 | Initial value false. |
| Species | scientificName | String, 1 | Unique. |
| Species | rank | TaxonRank, 1 | - |
| Species | feedingGuild | String, 0..1 | - |
| Species | sensitive | Boolean, 1 | Derived: True while the rule version in force marks it sensitive. A species with no setting in that version takes the mark and the categories of the values it replaces (A198), those of the most threatened one in a merge, until a coordinator changes them in a new version (UC-43 V3). |
| Species | identifiedIndividually | Boolean, 1 | Initial value false. |
| TaxonomicGroup | name | String, 1 | - |
| TaxonomicGroup | rank | TaxonRank, 1 | - |
| SpeciesGroup | name | String, 1 | Unique. |
| ThreatCategoryProposal | threatList | ThreatList, 1 | - |
| ThreatCategoryProposal | category | ThreatCategory, 1 | - |
| ThreatCategoryProposal | state | ThreatCategoryProposalState, 1 | Derived: Accepted once a rule version takes it in; Rejected once a coordinator rejects it with her reason; Pending otherwise. |
| ThreatCategoryProposal | rejectionReason | String, 0..1 | - |
| Individual | code | String, 0..1 | - |
| Individual | description | String, 0..1 | - |
| Individual | confirmed | Boolean, 1 | Derived: True once the individual has its code: an expert created it in the catalogue (UC-49), or the individual field became Final on the proposal and PACHA gave it the next code never used (UC-48 V1.2, [D-286](../decisions.md#phase-2-requirements-september-to-november-2026)). derive: self.code->notEmpty() |
| Individual | deletedAt | DateTime, 0..1 | - |
| Individual | state | IndividualState, 1 | Derived: Merged while a merge it was absorbed by is not undone; else Deleted, Confirmed or Proposed. |
| Individual | lastSeen | DateTime, 0..1 | Derived: The capture time of its latest sighting. |
| Individual | sightingCount | Integer, 1 | Derived: How many sightings it has (A79). |
| Characteristic | wording | MultilingualText, 1 | - |
| ReferencePhoto | flank | Flank, 1 | - |
| ReferencePhoto | best | Boolean, 1 | Initial value false. |
| ReferencePhoto | addedAt | DateTime, 1 | - |
| Merge | mergedAt | DateTime, 1 | - |
| Merge | undoneAt | DateTime, 0..1 | - |

### Annotation and review

| Concept | Kind | What it is |
| --- | --- | --- |
| Observation (C10) | dependent, abstract | One classification of one observation field of a sequence, for one track when the field is answered per animal: a person's answer or a model's proposal. Camtrap DP's observation differs: the export writes the values of a field of a sequence as Camtrap DP observations ([D-1054](../decisions.md#the-model-and-how-it-is-reviewed)). |
| Answer (C112) | dependent | A kind of observation that a person made: what she records for one observation field of a sequence, as a value, not visible or unknown, with a comment if she wishes. |
| Proposal (C113) | dependent | A kind of observation that a model made: the value an inference run writes for one observation field of a sequence, with its probability. |
| Discard (C89) | dependent | A coordinator's act that stops a group of answers from counting, with her reason, such as the discard of the 140 answers of batch RIV26-0516-c7d0 because the box tool was used wrongly. |
| BehaviourSpan (C50) | dependent | A stretch of one animal's track marked together with a behaviour: the animal shows that behaviour there. |
| FieldOfASequence (C51) | dependent | One observation field of one sequence, for one track when the field is answered per animal, such as the species of RIV03_R1-0437, track 1. |
| ShownField (C81) | dependent | A field of a sequence whose answers a coordinator showed on purpose, with the moment she did. For a coordinator who is also an expert, the field then leaves her review work ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)); for one who still had to answer its sequence, her answers on that sequence close ([D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Batch (C7) | dependent, abstract | A set of whole sequences, or, in a review batch, of doubtful fields, prepared for distribution. |
| AnnotationBatch (C52) | dependent | A batch of whole sequences, each asked the observation fields the coordinator chose. |
| ReviewBatch (C53) | dependent | A batch of doubtful fields that the coordinator cuts from the review queue, by species group or survey. |
| HeldField (C103) | dependent | One doubtful field as one review batch holds it, with the period the batch held it. |
| BatchMembership (C54) | dependent | One stay of one sequence in one annotation batch, with its rank and its period. |
| Freeing (C102) | dependent | A coordinator's act that takes sequences out of an annotation batch while the batch goes on, with her reason, such as the freeing of the 57 sequences nobody had answered in batch RIV26-0518-3c9e. |
| Assignment (C8) | dependent, abstract | A piece of work given to one person: a batch to work, or fields of a sequence an expert escalates to another expert or a specialist. |
| BatchAssignment (C82) | dependent | An assignment of one batch to one person, such as the assignment of batch RIV25-0918-3a6e to one annotator. |
| Escalation (C83) | dependent | Fields of a sequence an expert hands to another expert or a specialist, with her doubt as a message in each field's conversation. |
| GiveBack (C104) | dependent | A specialist's return of one field escalated to her, with her reason, such as a specialist's return of the species of RIV07_R2-0133 because nothing that tells the two guans apart is visible. |
| AssignmentClosing (C84) | dependent, abstract | How an assignment ended before its work was done: handed back, reassigned or cancelled. |
| HandBack (C85) | dependent | A person's return of an assignment unfinished, with one of six reasons, or PACHA's return of a specialist's assignment when her time runs out. |
| Reassignment (C86) | dependent | A coordinator's replacement of one person on an assignment, which closes it and issues a new one, such as one annotator replacing another on batch RIV25-0918-3a6e. |
| Cancellation (C87) | dependent | A coordinator's cancellation of one assignment, alone or with its whole batch, with her reason. |
| Message (C55) | dependent | One dated, signed message about one field of a sequence, in that sequence's conversation, such as the doubt that opens a flag. |
| MessageErasure (C88) | dependent | A coordinator's erasure of one message's text, with her reason, such as a landowner's phone number; «mensaje eliminado» keeps the message's place. |
| ReviewQueueEntry (C56) | dependent | One doubtful field waiting in the review queue, with the reason that sent it, such as a random check, «Comprobación al azar». |
| PrioritisedSet (C57) | dependent | The sequences an expert releases, ranked by how much the model would learn from a human answer. PACHA keeps the set until a coordinator first cuts it into batches, and nothing of it afterwards. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| Observation | classificationMethod | ClassificationMethod, 1 | Derived: human for an answer, machine for a proposal: read from the subclass (Camtrap DP). |
| Observation | classificationTimestamp | DateTime, 1 | - |
| Observation | arrivedAt | DateTime, 0..1 | - |
| Observation | numberValue | Real, 0..1 | - |
| Answer | answerKind | AnswerKind, 1 | Initial value value. |
| Answer | flagged | Boolean, 1 | Derived: True while the answer has a doubt (A102). A flag is a mark on a current answer, never a state; it names one field of one animal ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026), [D-749](../decisions.md#phase-2-requirements-september-to-november-2026)). derive: self.doubt->notEmpty() |
| Answer | comment | String, 0..1 | - |
| Answer | timeTaken | Duration, 0..1 | - |
| Answer | timeEstimated | Boolean, 1 | Initial value false. |
| Answer | authorRole | Role, 0..1 | - |
| Answer | notCountedReason | NotCountedReason, 0..1 | Derived: Why it does not count: its author's role or access had ended, or her assignment or her answers had closed, when it arrived; a coordinator discarded it; it broke the consistency rules; or it names an individual of a species that did not become Final. Empty while it counts. Empty also while a coordinator's later count stands. |
| Answer | countedLaterAt | DateTime, 0..1 | - |
| Answer | counted | Boolean, 1 | Derived: True with no reason against it, or when a coordinator counted it later than the latest reason against it arose. |
| Answer | acceptedProposal | Boolean, 1 | Derived: True when it accepted at least one proposal. derive: self.acceptedProposals->notEmpty() |
| Answer | replyOpenedAt | DateTime, 0..1 | - |
| Answer | locked | Boolean, 1 | Derived: True in three cases. An expert's or a specialist's answer locks when it is saved, because she then sees the earlier answers on its field ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). An annotator's answer locks once she opens the experts' reply to her flag on the same sequence (replyOpenedAt, [D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). A coordinator's answer locks once she shows on purpose the answers of its sequence (ShownField, [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Answer | notBlind | Boolean, 1 | Derived: True for a coordinator's answer given after she showed the field's answers on purpose (ShownField); the calibration does not learn from it. |
| Answer | blanked | Boolean, 1 | Initial value false. |
| Answer | viewFlanks | ViewFlank, * | The flank that the answer's author marked on each view of the animal, picked or not, at most one for a medium. The attribute came after the conceptual model, on 24 December 2026 ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| Answer | state | AnswerState, 1 | Derived: Superseded once its author gives a newer answer on the same field of the sequence. |
| Proposal | classificationProbability | Real, 0..1 | - |
| Proposal | modelCategory | String, 0..1 | - |
| Discard | discardedAt | DateTime, 1 | - |
| Discard | reason | String, 1 | - |
| BehaviourSpan | span | `Interval<DateTime>`, 1 | - |
| FieldOfASequence | state | FieldState, 1 | Derived: From its current, counted answers by the consensus rule, recomputed on every computer. |
| FieldOfASequence | finalKind | FinalKind, 0..1 | Derived: How it is Final: with a value, as not visible, or as unknown by the experts' agreement. Empty while it is not Final. |
| FieldOfASequence | finalNumber | Real, 0..1 | Derived: For a number field Final: the value the rule reached, such as a count of 2. |
| FieldOfASequence | lead | Real, 1 | Derived: How far the value ahead leads the next value, in points: the log-odds ln(r/(1-r)) that the consensus rule adds for each answer of reliability r, so an answer at 0.80 adds 1.39 points. |
| FieldOfASequence | answersStillNeeded | Integer, 1 | Derived: How many more agreeing answers the rule needs. |
| FieldOfASequence | needsAnotherExpert | Boolean, 1 | Derived: True while the field waits for an expert or a specialist and the organisation has none who may answer it ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)). With one active expert, such a field is her unknown, her answer at a coarser rank where a finer rank is asked, her own flag or a field she answered as an annotator ([D-914](../decisions.md#phase-2-requirements-september-to-november-2026)); a field she escalated to nobody ([D-941](../decisions.md#phase-2-requirements-september-to-november-2026)); a Final field that her correction left Final ([D-996](../decisions.md#phase-2-requirements-september-to-november-2026)) or reopened (UC-16 V10); a field whose answers she was shown on purpose ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)); or a field she doubted in an analysis ([D-1014](../decisions.md#phase-2-requirements-september-to-november-2026)). With no expert, the answered sequences that a repeated import changed wait there too (UC-14 V1). The coordinators see the field on their list «necesita otro experto o un especialista». |
| FieldOfASequence | finalUnderWaiver | Boolean, 1 | Derived: True when it became Final under the waiver of an absent expert; it stays Final until an expert answers. |
| FieldOfASequence | namesSensitiveSpecies | Boolean, 1 | Derived: True when any current answer names a sensitive species; the strict rule then applies. |
| FieldOfASequence | disputedBlank | Boolean, 1 | Derived: True for a field Final as blank that an animal answer or a newer detector disputes. |
| ShownField | shownAt | DateTime, 1 | - |
| Batch | code | BatchCode, 1 | Unique. |
| Batch | cancelReason | String, 0..1 | - |
| Batch | deletedAt | DateTime, 0..1 | - |
| Batch | difficultyOverride | BatchDifficulty, 0..1 | - |
| Batch | computedDifficulty | BatchDifficulty, 1 | Derived: Easy, medium or hard, estimated from what PACHA already stores: the share of night media and of clips, the models' uncertainty, the animals per sequence and the disagreement between models. The estimate never runs a model ([D-328](../decisions.md#phase-2-requirements-september-to-november-2026), [D-329](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Batch | completedAt | DateTime, 0..1 | Derived: The stamp at which its last held sequence or field became complete. It stays when a coordinator later discards the batch's answers. |
| Batch | state | BatchState, 1 | Derived: Cancelled with a cancel reason, Deleted with a deletion date, Complete once it has a completion moment, Open otherwise. |
| Batch | onOffer | Boolean, 1 | Derived: Open, its rule still needs more people, counted at default weights, and, for an annotation batch, not held off. |
| Batch | coordinatorsOnly | Boolean, 1 | Derived: True when it asks a field kept to coordinators; only coordinators see it. |
| AnnotationBatch | blind | Boolean, 1 | Initial value false. |
| AnnotationBatch | heldOffOffer | Boolean, 1 | Initial value false. |
| AnnotationBatch | priority | Integer, 0..1 | Derived: The best rank its sequences had in the released prioritised set it was cut from, rank 1 being the highest priority: the first batch cut from a set holds its first ranks. Empty for a batch not cut from a released set ([D-492](../decisions.md#phase-2-requirements-september-to-november-2026), [D-974](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| ReviewBatch | isExpertsCheck | Boolean, 1 | Initial value false. |
| HeldField | period | `Interval<DateTime>`, 1 | - |
| HeldField | held | Boolean, 1 | Derived: True while its period is open and the batch is open. |
| BatchMembership | rank | Integer, 0..1 | - |
| BatchMembership | period | `Interval<DateTime>`, 1 | - |
| BatchMembership | held | Boolean, 1 | Derived: True while its period is open, the sequence is not complete and the batch is open. |
| BatchMembership | freedBecause | MembershipEnd, 0..1 | Derived: Why the batch stopped holding it: the sequence became complete, a coordinator moved it out, or it was withdrawn from annotation. Moved out by a coordinator when it has a freeing. |
| Freeing | freedAt | DateTime, 1 | - |
| Freeing | reason | String, 1 | - |
| Assignment | issuedAt | DateTime, 1 | - |
| Assignment | openedAt | DateTime, 0..1 | - |
| Assignment | timeLimit | Duration, 0..1 | - |
| Assignment | kind | AssignmentKind, 1 | Derived: Annotation or review from its batch's kind; escalation for an escalation. |
| Assignment | lastAnswerAt | DateTime, 0..1 | Derived: The time of the latest answer given through it. |
| Assignment | completedAt | DateTime, 0..1 | Derived: The stamp at which nothing was first left for its person. It stays when a coordinator later discards her answers (UC-07 V5.2, [D-167](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Assignment | state | AssignmentState, 1 | Derived: Handed back, Reassigned or Cancelled from its closing; Complete once it has a completion moment; Being worked once opened; Issued otherwise. An escalation is Handed back once its specialist gave back every field, and Complete once no field is left and she gave back fewer (UC-19 E8.2); her reason is on each give-back. |
| GiveBack | givenBackAt | DateTime, 1 | - |
| GiveBack | reason | String, 1 | - |
| AssignmentClosing | closedAt | DateTime, 1 | - |
| HandBack | reason | HandBackReason, 1 | - |
| HandBack | note | String, 0..1 | - |
| Reassignment | reason | String, 1 | - |
| Cancellation | reason | String, 1 | - |
| Message | text | String, 0..1 | - |
| Message | writtenAt | DateTime, 1 | - |
| Message | authorRole | Role, 1 | - |
| Message | instant | Duration, 0..1 | - |
| Message | erased | Boolean, 1 | Derived: True once it has an erasure; «mensaje eliminado» then keeps its place. |
| MessageErasure | erasedAt | DateTime, 1 | - |
| MessageErasure | reason | String, 1 | - |
| ReviewQueueEntry | reason | ReviewReason, 1 | Derived: Why the field entered the review queue, such as a random check, «Comprobación al azar»; the expert reads it in «Por qué llegó aquí» (UC-16). PACHA derives it from the record that sent the field, as the dictionary's review queue lists them, since queues stay derived ([D-265](../decisions.md#records-and-trust)): a flag, answers that disagree, a disputed blank, a draw for the random check or the blank sweep, an audit's disagreement, an individual to confirm, a sensitive species, or an expert's doubt from an analysis, which is her own record (A105, [D-1014](../decisions.md#phase-2-requirements-september-to-november-2026)). A draw for the random check or the blank sweep is itself derived: every computer computes it from the sequence’s identifier, the arrival stamp of the record that made the sequence’s last field Final and the version of the consensus rule in force when that record arrived ([D-1095](../decisions.md#design-points-fixed-before-the-code)), and compares it with the share of the rule (ConsensusRule.randomCheckShare and blankAuditShare, [D-1085](../decisions.md#design-points-fixed-before-the-code)). |
| ReviewQueueEntry | enteredQueueAt | DateTime, 1 | Derived: When the field entered the review queue for this reason: the arrival time of the record that sent it there ([D-371](../decisions.md#records-and-trust)). The wait that Organisation.reminderWaitDays measures runs from this time. |
| ReviewQueueEntry | waiting | Boolean, 1 | Derived: True until a review batch holding the field gets the expert answers its reason needs. |
| PrioritisedSet | releasedAt | DateTime, 1 | - |
| PrioritisedSet | size | Integer, 1 | Derived: The number of sequences the expert released. derive: self.sequences->size() |

### Consensus and calibration

| Concept | Kind | What it is |
| --- | --- | --- |
| ConsensusRule (C12) | independent, history | One version of the organisation's consensus rule: every parameter of its two algorithms as one coordinator signed them, with the first settings of the fields added since. Version 8, for example, raised the minimum of agreeing people from 3 to 4. |
| FieldConsensusSetting (C58) | dependent | The agreeing answers one rule version asks of one restricted field. |
| NumberFieldSetting (C107) | dependent | The range and the tolerance one rule version gives one number field, such as 0 to 120 cm and 2 cm for «Largo de la cola». |
| GroupConsensusSetting (C90) | dependent | The accepted rank one rule version gives one species group, such as genus for small rodents. |
| SpeciesConsensusSetting (C91) | dependent | The threat categories and the sensitive mark one rule version gives one species, such as Endangered on both lists for the mountain tapir. |
| Calibration (C59) | dependent | The signed record that sets each person's reliability per species group and field, and each model's precision per category, learned from the fields an expert confirmed. |
| Reliability (C60) | dependent, abstract | The probability that one person's answer is right, for one species group or one field, as one calibration learned it. |
| GroupReliability (C108) | dependent | The probability that one person's species answer is right, for one species group, as one calibration learned it. |
| FieldReliability (C109) | dependent | The probability that one person's answer to one field other than the species is right, as one calibration learned it. |
| RoleAverage (C61) | dependent | One role's average reliability in a calibration, toward which each person's learned value is pulled. |
| DrawingWeight (C62) | dependent | One person's box weight and behaviour-span weight in a calibration; they weigh her boxes and her spans in the weighted medians. |
| ModelPrecision (C63) | dependent | One model's precision for one category, a value it predicts, as one calibration learned it. |
| Audit (C105) | dependent | One run of the audit of the rule, kept whether the coordinator accepts the calibration or keeps the values in use. |
| AuditDisagreement (C64) | dependent | A field of a sequence on which one of the audit's two models is surer of another value than the rule, which sends it to the experts. |

The following table gives the attributes of these concepts, with the rule of each derived attribute:

| Concept | Attribute | Type and multiplicity | Note |
| --- | --- | --- | --- |
| ConsensusRule | number | Integer, 1 | Derived: 1 for the version PACHA gives every organisation with the defaults; one more than the version it replaces. |
| ConsensusRule | signedAt | DateTime, 1 | - |
| ConsensusRule | arrivedAt | DateTime, 1 | - |
| ConsensusRule | inForce | `Interval<DateTime>`, 1 | Derived: from self.arrivedAt to self.replacedBy.arrivedAt, open while no version replaces it. |
| ConsensusRule | ordinaryTarget | Real, 1 | Initial value 0.95. |
| ConsensusRule | sensitiveTarget | Real, 1 | Initial value 0.985. |
| ConsensusRule | annotatorStartingReliability | Real, 1 | Initial value 0.80. |
| ConsensusRule | expertStartingReliability | Real, 1 | Initial value 0.97. |
| ConsensusRule | minimumAgreeingPeople | Integer, 1 | Initial value 3. |
| ConsensusRule | animalAnswerWeight | Real, 1 | Initial value 1. |
| ConsensusRule | blankAnswerWeight | Real, 1 | Initial value 0.5. |
| ConsensusRule | blankMinimumAnnotators | Integer, 1 | Initial value 4. |
| ConsensusRule | detectorBlankWeight | Real, 1 | Initial value 1.39. |
| ConsensusRule | answersBeforeExperts | Integer, 1 | Initial value 5. |
| ConsensusRule | sensitiveSpeciesExperts | Integer, 1 | Initial value 2. |
| ConsensusRule | annotatorsBesideOneExpert | Integer, 1 | Initial value 2. |
| ConsensusRule | individualNeedsExpert | Boolean, 1 | Initial value true. |
| ConsensusRule | countToleranceShare | Real, 1 | Initial value 0.1. |
| ConsensusRule | blankAuditShare | Real, 1 | Initial value 0.10. |
| ConsensusRule | randomCheckShare | Real, 1 | Initial value 0.10. |
| ConsensusRule | auditLine | Real, 1 | Initial value 0.70. |
| ConsensusRule | boxMatchOverlap | Real, 1 | Initial value 0.5. |
| FieldConsensusSetting | agreeingAnswers | Integer, 1 | Initial value 1. |
| NumberFieldSetting | range | `Interval<Real>`, 1 | - |
| NumberFieldSetting | tolerance | Real, 1 | - |
| GroupConsensusSetting | acceptedRank | TaxonRank, 1 | - |
| SpeciesConsensusSetting | iucnCategory | ThreatCategory, 0..1 | - |
| SpeciesConsensusSetting | nationalCategory | ThreatCategory, 0..1 | - |
| SpeciesConsensusSetting | sensitive | Boolean, 1 | Initial value false. |
| Calibration | signedAt | DateTime, 1 | - |
| Calibration | arrivedAt | DateTime, 1 | - |
| Calibration | number | Integer, 1 | Derived: 1 for the organisation’s first calibration; one more than the calibration it replaces. A saved analysis names the calibration in force by it. |
| Reliability | value | Real, 1 | - |
| Reliability | easyScore | Real, 0..1 | - |
| Reliability | hardScore | Real, 0..1 | - |
| Reliability | atBound | Boolean, 1 | Initial value false. |
| RoleAverage | average | Real, 1 | - |
| RoleAverage | easyAverage | Real, 1 | - |
| RoleAverage | hardAverage | Real, 1 | - |
| RoleAverage | pullStrength | Real, 1 | - |
| RoleAverage | boxMiss | Real, 0..1 | - |
| RoleAverage | spanWeight | Real, 0..1 | - |
| DrawingWeight | boxMiss | Real, 1 | - |
| DrawingWeight | boxWeight | Real, 1 | Derived: 1 / boxMiss. |
| DrawingWeight | spanWeight | Real, 1 | - |
| ModelPrecision | precision | Real, 1 | - |
| Audit | madeAt | DateTime, 1 | - |
| AuditDisagreement | foundBy | AuditModel, 1 | - |
| AuditDisagreement | confidence | Real, 1 | - |

## Kept outside the conceptual model

The module also keeps the following items, which the model leaves out:

| Item | Why the model leaves it out |
| --- | --- |
| Partition lock | S12: A partition request locks the whole level it asks for, and a lock lapses 10 minutes after the computer stops answering ([D-535](../decisions.md#phase-2-requirements-september-to-november-2026), [D-904](../decisions.md#phase-2-requirements-september-to-november-2026)). The lock describes how the software runs, so the model leaves it out. |

## Rules

The module guards the following rules:

- A field's state (Unannotated, Open, Final) is derived from its counted answers by the consensus rule and never stored ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026), TC-12). Only a field is Final, and a sequence is complete when every field its batch asks for is Final, answered not visible, or closed by an expert as not decidable ([D-269](../decisions.md#consensus-and-review)).
- Every computer that holds the same answers and the same rule version derives the same states (TC-12, QA-4).
- An observation is one person's answer or one model's proposal, never both; only a proposal carries a probability and a model category ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026), [D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026), [D-922](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A person's newer answer on the same field makes her older one Superseded, and an answer never returns to Current ([D-241](../decisions.md#phase-2-requirements-september-to-november-2026), [D-419](../decisions.md#phase-2-requirements-september-to-november-2026)).
- An answer names the assignment it came through; only an expert's correction of a Final field names none ([D-544](../decisions.md#phase-2-requirements-september-to-november-2026), UC-18).
- Only one open annotation batch holds a sequence at a time ([D-493](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A batch asks at least one field, and no field depends on itself through a chain ([D-499](../decisions.md#phase-2-requirements-september-to-november-2026), [D-805](../decisions.md#phase-2-requirements-september-to-november-2026)).
- An open review batch holds no field another open review batch holds, except fields drawn for the experts' check ([D-517](../decisions.md#phase-2-requirements-september-to-november-2026), [D-742](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Every parameter of a rule version lies inside its range, and the rule version in force gives each species group an accepted rank ([D-700](../decisions.md#phase-2-requirements-september-to-november-2026), [D-294](../decisions.md#phase-2-requirements-september-to-november-2026), [D-702](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A species that the IUCN list or Ecuador's list gives as Vulnerable or worse is sensitive in that rule version ([D-696](../decisions.md#consensus-and-review), [D-1000](../decisions.md#phase-2-requirements-september-to-november-2026)).
- An organisation has exactly one species field and at most one individual field, and species are the values of the species field only ([D-802](../decisions.md#phase-2-requirements-september-to-november-2026), [D-286](../decisions.md#phase-2-requirements-september-to-november-2026), [D-221](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A field of a sequence uses the proposals of one version of a model from one run. A later result of the same version stays in the history and is not used ([D-926](../decisions.md#phase-2-requirements-september-to-november-2026), [D-601](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Two tracks of one sequence never share a number, a box lies on a medium of its track's sequence, and only the detector's boxes carry a score ([D-288](../decisions.md#phase-2-requirements-september-to-november-2026), [D-687](../decisions.md#phase-2-requirements-september-to-november-2026), [D-918](../decisions.md#phase-2-requirements-september-to-november-2026)).
- Two individuals of one organisation never share a code, whether in the catalogue, merged or deleted, and a merge joins two different individuals of one species ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1015](../decisions.md#phase-2-requirements-september-to-november-2026), UC-49 E1).
- A message keeps its text until a coordinator erases it, and a reply concerns the field of the message it answers ([D-957](../decisions.md#phase-2-requirements-september-to-november-2026), [D-276](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A reliability is for one species group or one field, never both ([D-723](../decisions.md#phase-2-requirements-september-to-november-2026), [D-715](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A not-public mark stays until a coordinator lifts it, and a later answer or proposal that shows a person or a vehicle sets a new mark ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)).

The concepts carry the following invariants:

- I-11, Track: Two tracks of one sequence never share a number ([D-288](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator labels tracks: each animal the detector finds and the tracker follows is one track in a sequence).
- I-12, BoundingBox: A box lies on a medium of its observation's sequence, and its observation is on a field answered per animal ([D-687](../decisions.md#phase-2-requirements-september-to-november-2026): An observation's box on each frame is the weighted median of each side of the matched boxes people drew; [D-288](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator labels tracks: each animal the detector finds and the tracker follows is one track in a sequence).
- I-13, BoundingBox: Only the detector's boxes carry a score ([D-918](../decisions.md#phase-2-requirements-september-to-november-2026): For a detector the evaluation also keeps every box of every test photo with its score).
- I-14, ObservationField: No field depends on itself through a chain of dependencies ([D-805](../decisions.md#phase-2-requirements-september-to-november-2026): A field may depend on any other field; a batch asks the fields it depends on where not Final; no circles).
- I-15, ObservationField: A fixed field is never retired and never restricted. A field is a number field exactly when its kind is number; it takes one answer per animal, one value per answer and no list of values ([D-802](../decisions.md#phase-2-requirements-september-to-november-2026): 'Cuántos' (count) and 'Tipo de observación' belong to PACHA and stay fixed; organisations add their own fields beside them; [D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance).
- I-50, ObservationField: An organisation has exactly one species field and at most one individual field, and the individual field holds no list of values ([D-802](../decisions.md#phase-2-requirements-september-to-november-2026): 'Cuántos' (count) and 'Tipo de observación' belong to PACHA and stay fixed; organisations add their own fields beside them; [D-286](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator proposes the individual and experts confirm it; the field becomes Final only after the species field).
- I-72, ObservationField: Two fields of one organisation never share a name, and two values of one field never share a name, in any language and whatever the capitals; retired ones count ([D-806](../decisions.md#phase-2-requirements-september-to-november-2026): The translation of a name the organisation writes is optional; a missing one shows the name as written).
- I-51, FieldValue: The values of the species field are species, and no other field holds a species ([D-221](../decisions.md#phase-2-requirements-september-to-november-2026): The organisation configures its own species list through a use case; [D-223](../decisions.md#phase-2-requirements-september-to-november-2026): Each organisation defines its observation fields (species, sex, behaviour, others) and their values; UC-43 manages them).
- I-58, TaxonomicGroup: Two taxonomic groups of one organisation never share a rank and a name ([D-768](../decisions.md#phase-2-requirements-september-to-november-2026): An expert's or specialist's specialty is chosen from a standard list: taxonomic groups of the organisation's species list).
- I-75, ThreatCategoryProposal: A proposal is accepted or rejected, never both ([D-946](../decisions.md#phase-2-requirements-september-to-november-2026): Threat categories and the list of sensitive species belong to the coordinators; an expert's species table only proposes).
- I-16, Individual: Two individuals of one organisation never share a code, whether they are in the catalogue, merged or deleted ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49)).
- I-68, Individual: Only a Proposed individual has no code ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49)).
- I-73, Individual: An individual carries only characteristics of its species' list ([D-983](../decisions.md#phase-2-requirements-september-to-november-2026): Experts keep each species' list of characteristics for telling individuals apart, each change signed by its author).
- I-74, Individual: An individual has at most one best reference photo ([D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49)).
- I-17, Merge: A merge joins two different individuals of one species ([D-1015](../decisions.md#phase-2-requirements-september-to-november-2026): An expert can undo a merge of two individuals; both codes return and the merge stays in the history).
- I-20, Observation: An observation's values belong to its field: one value unless the field allows several, none for a number field or the individual field. Only an observation of the individual field names an individual ([D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance; [D-688](../decisions.md#phase-2-requirements-september-to-november-2026): A behaviour answered with several values votes value by value; a value added later gets no votes from earlier answers).
- I-61, Observation: A field of a sequence holds the proposals of one model from at most one run with the usual settings; a later result of the same model stays only in the history ([D-926](../decisions.md#phase-2-requirements-september-to-november-2026): When two results of one model version reach a sequence, the earliest counts and the later stays in the history; [D-601](../decisions.md#phase-2-requirements-september-to-november-2026): When a record reaches the cloud twice, the copy with the earliest stamp counts).
- I-19, Answer: An answer names the assignment it came through; only an expert's correction of a Final field comes through none (UC-18) ([D-544](../decisions.md#phase-2-requirements-september-to-november-2026): Replacing a person closes her assignment as Reassigned and issues a new one; each answer must name its assignment).
- I-52, Answer: One person's current answers never name one individual on two tracks of the same sequence ([D-450](../decisions.md#phase-2-requirements-september-to-november-2026): Candidate individuals show those seen at the station first; each shows its characteristics; one individual per track per sequence).
- I-64, Answer: An answer accepts only proposals made on its own field of the sequence, and it names the value or the individual of each ([D-459](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator answers field by field, animal by animal; each value records whether it accepted a proposal and from which model).
- I-66, Answer: The views an answer picks are media of its sequence, and only an answer to the individual field picks views.
- I-23, BehaviourSpan: A span marks a value its observation names ([D-688](../decisions.md#phase-2-requirements-september-to-november-2026): A behaviour answered with several values votes value by value; a value added later gets no votes from earlier answers; [D-804](../decisions.md#phase-2-requirements-september-to-november-2026): A new field takes one answer per animal or time ranges along the track, as its creator chooses).
- I-24, FieldOfASequence: Two fields of a sequence never share sequence, field and track ([D-254](../decisions.md#phase-2-requirements-september-to-november-2026): The consensus rule applies to each observation field apart; each field of a sequence has its own state).
- I-25, FieldOfASequence: The track of a field of a sequence belongs to that sequence ([D-749](../decisions.md#phase-2-requirements-september-to-november-2026): A flag names one field of one animal; she answers each doubtful field blind).
- I-27, AnnotationBatch: Only one open annotation batch holds a sequence at a time ([D-493](../decisions.md#phase-2-requirements-september-to-november-2026): Only one open annotation batch holds a sequence at a time).
- I-29, ReviewBatch: An open review batch holds no field another open review batch holds, except fields drawn for the experts' check ([D-517](../decisions.md#phase-2-requirements-september-to-november-2026): UC-06 approved: review batches do not overlap; a split or merge ends the batches it came from, as deleted; [D-742](../decisions.md#phase-2-requirements-september-to-november-2026): At least three experts answer the same sequences blind to measure their own error; a specialist may take part).
- I-65, Escalation: The doubts of an escalation concern its escalated fields, one doubt at most for each field ([D-271](../decisions.md#phase-2-requirements-september-to-november-2026): Each sequence has a conversation of dated, signed messages; a flag's or escalation's doubt is its first message; [D-276](../decisions.md#phase-2-requirements-september-to-november-2026): Each message names the observation field it concerns; a reply concerns the field of the message it answers).
- I-67, GiveBack: A give-back returns a field of its escalation, once.
- I-53, HandBack: «another reason» carries a note ([D-482](../decisions.md#phase-2-requirements-september-to-november-2026): A hand-back carries one of six reasons; the reason 'other' needs a note; any reason may carry one).
- I-33, Message: A reply concerns the field of the message it answers ([D-276](../decisions.md#phase-2-requirements-september-to-november-2026): Each message names the observation field it concerns; a reply concerns the field of the message it answers).
- I-34, Message: A message keeps its text until a coordinator erases it, and holds none after ([D-957](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator erases a message's text everywhere, with a reason; the mark 'mensaje eliminado' stays in its place).
- I-36, ConsensusRule: Every parameter lies inside its range. The targets run from 0.51 to 0.995, the sensitive one no lower than the ordinary one. The starting reliabilities run from 0.51 to 0.99 for an annotator and to 0.995 for an expert. Agreeing people and blank annotators run from 1 to 10, and both answer weights from 0.1 to 2. The detector's vote runs from 0 to half the ordinary target's points. The answers before the experts run from 5 to 50, never fewer than the agreeing people. The experts of a sensitive species run from 1 to 3 and the annotators beside one expert from 1 to 5. The count's tolerance runs from 0 to 0.5, both audit shares from 0.01 to 0.5, the audit line from 0.51 to 0.99 and the overlap from 0.10 to 0.95 ([D-700](../decisions.md#phase-2-requirements-september-to-november-2026): Every parameter of the rule has a range PACHA checks; a value outside it is refused, naming the parameter and range; [D-741](../decisions.md#consensus-and-review): A sensitive species' species field needs two agreeing experts, or one expert and two annotators; both numbers are parameters).
- I-54, ConsensusRule: The rule version in force gives each species group of its organisation an accepted rank ([D-294](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator sets each species group's accepted rank; a species field Final there or finer lets the sequence complete; [D-702](../decisions.md#phase-2-requirements-september-to-november-2026): The accepted rank of each species group decides when PACHA stops asking about a sequence, not how ranks are voted).
- I-70, FieldConsensusSetting: The agreeing answers of a restricted field run from 1 to 10 ([D-955](../decisions.md#privacy-and-storage): For each restricted field the coordinators choose whether experts and specialists also see and answer it; agreeing answers set).
- I-69, NumberFieldSetting: A number field's range has its lower end below its upper end, and its tolerance lies between 0 and the range's width ([D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance).
- I-62, SpeciesConsensusSetting: A species that either list gives as Vulnerable or worse is sensitive in that rule version ([D-696](../decisions.md#consensus-and-review): A species the table lists as vulnerable or worse on the IUCN or Ecuador list stays sensitive; coordinators may add others; [D-1000](../decisions.md#phase-2-requirements-september-to-november-2026): Data Deficient or Not Evaluated species are not sensitive by default; a coordinator may add them).
- I-71, Calibration: A calibration holds one group reliability per person and species group, one field reliability per person and field, and one precision per model and value ([D-723](../decisions.md#phase-2-requirements-september-to-november-2026): One reliability per person and field and one per person and species group; the two tables are kept apart).

### States and transitions

The following table lists the concepts whose state changes, with the transitions and how PACHA keeps each state, citing the section of Object-Oriented Analysis and Design for Information Systems that applies:

| Concept | State attribute | States | Transitions | How the state is kept |
| --- | --- | --- | --- | --- |
| ThreatCategoryProposal | state | Pending, Accepted, Rejected | Pending -> Accepted: a coordinator accepts it, and the new rule version holds the category (UC-37 V2); Pending -> Rejected: a coordinator rejects it with her reason (UC-37 V3) | Derived (§8.2.3) from facts gained once (§9.3.2): the rule version that takes it in, or the reason it is rejected. |
| Individual | state | Proposed, Confirmed, Merged, Deleted | Proposed -> Confirmed: the individual field becomes Final on the proposal, with an expert among those who agree by default; PACHA then gives it the next code never used (UC-48 V1.2); Confirmed -> Merged: a merge absorbs it into another; Merged -> Confirmed: the merge is undone; Confirmed -> Deleted: an expert deletes it from the catalogue (UC-49 Delete) | Derived (§8.2.3); Merged comes from the merges, so an undo restores the earlier state. An individual an expert adds in UC-49 starts Confirmed, with the code she gives. |
| Answer | state | Current, Superseded | Current -> Superseded: her own newer answer on the same field of the sequence | Derived (§8.2.3); monotonic: an answer never returns to Current. |
| FieldOfASequence | state | Unannotated, Open, Final | Unannotated -> Open: the first answer; Open -> Final: the rule is met and no flag waits for an active expert; Final -> Open: the rule is no longer met after an expert's answer, a person's own newer answer ([D-419](../decisions.md#phase-2-requirements-september-to-november-2026)), a discard that leaves other counted answers ([D-967](../decisions.md#phase-2-requirements-september-to-november-2026)), answers a coordinator counts later ([D-900](../decisions.md#phase-2-requirements-september-to-november-2026)), a rule change or a calibration; Open -> Unannotated: every answer is discarded; Final -> Unannotated: every counted answer is discarded, as when a coordinator discards the answers of a complete batch (UC-06 V10) | Derived (§8.2.3) from the answers by the consensus rule; never recorded. |
| Batch | state | Open, Complete, Cancelled, Deleted | Open -> Complete: its last sequence or field becomes complete; Open -> Cancelled: a coordinator cancels it with a reason; Open -> Deleted: deleted while nothing points at it, or ended by a split or merge | Derived (§8.2.3) from facts gained once (§9.3.2): the completion moment, the cancel reason or the deletion date; it never returns to Open. |
| Assignment | state | Issued, Being worked, Complete, Handed back, Reassigned, Cancelled | Issued -> Being worked: she opens it; Issued, Being worked -> Complete: nothing is left for her; a later discard of her answers does not undo it ([D-167](../decisions.md#phase-2-requirements-september-to-november-2026)); Issued, Being worked -> Handed back: she gives it back with a reason, or a specialist's time runs out ([D-511](../decisions.md#phase-2-requirements-september-to-november-2026)); Issued, Being worked -> Reassigned: a coordinator replaces her and issues a new assignment ([D-544](../decisions.md#phase-2-requirements-september-to-november-2026)); Issued, Being worked -> Cancelled: a coordinator cancels it, alone or with its batch ([D-520](../decisions.md#phase-2-requirements-september-to-november-2026), [D-347](../decisions.md#phase-2-requirements-september-to-november-2026)) | Monotonic increasing (§9.3.2): the opening, the completion moment and the closing are gained once and never lost; the state is derived from them. |

### Enumerations

The following table lists the closed lists of values that the concepts use:

| Enumeration | Values | Decision |
| --- | --- | --- |
| Role | annotator, expert, specialist, coordinator, ML practitioner | [D-199](../decisions.md#phase-2-requirements-september-to-november-2026): The person record stays in the domain; volunteer and expert are roles, neither states nor subtypes; [D-397](../decisions.md#phase-2-requirements-september-to-november-2026): The specialist is a role of a person; a volunteer is no longer listed as a role. Volunteer is not a role ([D-397](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| TrackKind | animal, person, vehicle | [D-288](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator labels tracks: each animal the detector finds and the tracker follows is one track in a sequence |
| TrackOrigin | detected, drawn | [D-288](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator labels tracks: each animal the detector finds and the tracker follows is one track in a sequence; [D-469](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA fills a track between an animal's boxes with a filling model (EdgeTAM); a box records how it was made |
| BoxKind | placed, detected, filled | [D-469](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA fills a track between an animal's boxes with a filling model (EdgeTAM); a box records how it was made; [D-798](../decisions.md#phase-2-requirements-september-to-november-2026): In a blind batch the box score compares only boxes people placed, never boxes the filling model added. Dictionary row kind of a box; a filled box becomes placed, so the kinds stay values. |
| FieldKind | list of values, number, species, individual | [D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance. PACHA gives each organisation one species field; the individual field exists only where it identifies individuals (I-50). |
| AnswerGranularity | one answer per animal, time ranges along the track | [D-804](../decisions.md#phase-2-requirements-september-to-november-2026): A new field takes one answer per animal or time ranges along the track, as its creator chooses |
| LevelOfMeasurement | nominal, ordinal, ratio | [D-704](../decisions.md#phase-2-requirements-september-to-november-2026): Every field gets its own Krippendorff's alpha at its level of measurement; [D-793](../decisions.md#phase-2-requirements-september-to-november-2026): The life stage's alpha is ordinal: «Cría» before «Juvenil» before «Adulto» |
| FieldReaders | every member, coordinators only, coordinators, experts and specialists | [D-360](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator can mark further fields restricted; their values are kept from everyone else; marking is signed configuration; [D-955](../decisions.md#privacy-and-storage): For each restricted field the coordinators choose whether experts and specialists also see and answer it; agreeing answers set |
| TaxonRank | species, genus, family, order, class | [D-293](../decisions.md#phase-2-requirements-september-to-november-2026): The species field becomes Final at the finest rank the answers support; an answer counts at its rank and above; [D-294](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator sets each species group's accepted rank; a species field Final there or finer lets the sequence complete |
| ThreatList | IUCN, national | [D-696](../decisions.md#consensus-and-review): A species the table lists as vulnerable or worse on the IUCN or Ecuador list stays sensitive; coordinators may add others. The national list is the one the organisation names, the one the organisation follows ([D-399](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| ThreatCategoryProposalState | Pending, Accepted, Rejected | [D-946](../decisions.md#phase-2-requirements-september-to-november-2026): Threat categories and the list of sensitive species belong to the coordinators; an expert's species table only proposes |
| IndividualState | Proposed, Confirmed, Merged, Deleted | [D-286](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator proposes the individual and experts confirm it; the field becomes Final only after the species field; [D-1015](../decisions.md#phase-2-requirements-september-to-november-2026): An expert can undo a merge of two individuals; both codes return and the merge stays in the history |
| Flank | left, right | [D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49) |
| ClassificationMethod | human, machine | Camtrap DP values. |
| AnswerKind | value, not visible, unknown | [D-249](../decisions.md#phase-2-requirements-september-to-november-2026): An annotator's unknown is not a vote and sends the field to experts; an expert's unknown is a vote; [D-564](../decisions.md#phase-2-requirements-september-to-november-2026): An annotator's not visible is a value that counts; her unknown is a flag that sends the field to an expert |
| NotCountedReason | role or access ended, assignment closed, discarded by a coordinator, failed the consistency rules, named an individual of a corrected species, given after her answers closed | [D-370](../decisions.md#records-and-trust): Every act is checked on arrival against the state then; a failed act stays in the history, not counted; [D-967](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator may discard a Complete assignment's answers for some fields or all, with her reason. Every reason is derived; an arrival failure is judged at the cloud stamp ([D-370](../decisions.md#records-and-trust)). |
| AnswerState | Current, Superseded | [D-241](../decisions.md#phase-2-requirements-september-to-november-2026): An observation is one person's answer; her newer answer makes it Superseded; a flag is a mark, not a state; [D-419](../decisions.md#phase-2-requirements-september-to-november-2026): An annotator may answer again in her open assignment; the earlier answer is Superseded and the field is counted again. Spanish: Vigente, Reemplazada. |
| FieldState | Unannotated, Open, Final | [D-241](../decisions.md#phase-2-requirements-september-to-november-2026): An observation is one person's answer; her newer answer makes it Superseded; a flag is a mark, not a state; [D-269](../decisions.md#consensus-and-review): Final belongs to one field of a sequence; a sequence is complete once every field its batch asks is Final. Spanish: Sin anotar, Abierta, Final. |
| BatchState | Open, Complete, Cancelled, Deleted | [D-494](../decisions.md#phase-2-requirements-september-to-november-2026): A batch frees each sequence once it is complete; a batch is open until complete, cancelled or deleted; [D-347](../decisions.md#phase-2-requirements-september-to-november-2026): Q90: a batch people worked on is cancelled with a reason, never deleted; its answers stay and count |
| AssignmentState | Issued, Being worked, Complete, Handed back, Reassigned, Cancelled | [D-167](../decisions.md#phase-2-requirements-september-to-november-2026): Complete is terminal for an assignment; rework is a new assignment; the old one keeps its record; [D-346](../decisions.md#phase-2-requirements-september-to-november-2026): A hand-back closes the assignment as Handed back; the next person receives a new assignment. Spanish: Emitida, En curso, Completada, Devuelta, Reasignada, Cancelada. |
| AssignmentKind | annotation, review, escalation | [D-174](../decisions.md#phase-2-requirements-september-to-november-2026): Escalation records the hand-off as a new assignment to the expert chosen; no new state is added; [D-343](../decisions.md#phase-2-requirements-september-to-november-2026): Review happens only in review batches cut from the review queue of doubtful fields; escalation to a named person stays direct |
| HandBackReason | no time, too hard, a problem with the media, PACHA too slow on her computer, leaving the project, another reason, her time ran out | [D-482](../decisions.md#phase-2-requirements-september-to-november-2026): A hand-back carries one of six reasons; the reason 'other' needs a note; any reason may carry one; [D-511](../decisions.md#phase-2-requirements-september-to-november-2026): At a specialist's time limit PACHA hands her review assignment back, reason 'her time ran out'; no new state |
| ReviewReason | flag, answers disagree, disputed blank, blank drawn for the audit, disagreement of the audit, individual to confirm, sensitive species, random check, doubted in an analysis | [D-734](../decisions.md#phase-2-requirements-september-to-november-2026): A field reaches a review batch with one of its reasons, shown to the expert; 'Comprobación al azar' is one; [D-721](../decisions.md#phase-2-requirements-september-to-november-2026): A random 10% of Final sequences goes to an expert as a random check, and calibration learns from it. The interface writes «Especie sensible» and «Comprobación al azar» ([D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| AuditModel | MACE, hierarchical Dawid–Skene | [D-739](../decisions.md#phase-2-requirements-september-to-november-2026): The audit sends a field to experts when MACE or the hierarchical model favours another value above 70% |
| ThreatCategory | Extinct, Extinct in the Wild, Critically Endangered, Endangered, Vulnerable, Near Threatened, Least Concern, Data Deficient, Not Evaluated | [D-696](../decisions.md#consensus-and-review): A species the table lists as vulnerable or worse on the IUCN or Ecuador list stays sensitive; coordinators may add others; [D-1000](../decisions.md#phase-2-requirements-september-to-november-2026): Data Deficient or Not Evaluated species are not sensitive by default; a coordinator may add them. The IUCN Red List categories from the most threatened down, then the two with no assessment; PACHA reads the national list on the same scale. Vulnerable or worse marks a species sensitive by default. |
| FinalKind | value, not visible, unknown | [D-564](../decisions.md#phase-2-requirements-september-to-november-2026): An annotator's not visible is a value that counts; her unknown is a flag that sends the field to an expert; [D-748](../decisions.md#phase-2-requirements-september-to-november-2026): An expert's unknown is a vote; two experts' unknown make the field Final as unknown. A field is Final as unknown only by the experts' agreement. |
| MembershipEnd | complete, moved out by a coordinator, withdrawn from annotation | [D-494](../decisions.md#phase-2-requirements-september-to-november-2026): A batch frees each sequence once it is complete; a batch is open until complete, cancelled or deleted; [D-517](../decisions.md#phase-2-requirements-september-to-november-2026): UC-06 approved: review batches do not overlap; a split or merge ends the batches it came from, as deleted |
| BatchDifficulty | easy, medium, hard | [D-328](../decisions.md#phase-2-requirements-september-to-november-2026): A batch shows its share of night media and its difficulty, easy, medium or hard, with the reasons behind it; [D-329](../decisions.md#phase-2-requirements-september-to-november-2026): Estimating a batch's difficulty never runs a model; it uses only what PACHA already stores. The estimate PACHA shows with every batch, which a coordinator may override (UC-06). |

### Primitives

The following table lists the values built from several parts:

| Primitive | Structure | Rule |
| --- | --- | --- |
| Box | bboxX, bboxY, bboxWidth, bboxHeight: Real | Each between 0 and 1, relative to the width and height of the medium; bboxX + bboxWidth ≤ 1 and bboxY + bboxHeight ≤ 1 (Camtrap DP). |
| MultilingualText | original: String; originalLanguage: the language it was written in; translations: at most one String per language PACHA offers | The original is never empty; a missing translation shows the original as written ([D-806](../decisions.md#phase-2-requirements-september-to-november-2026), [D-807](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| BatchCode | survey code, month and day, four hexadecimal characters, joined by hyphens | Such as RIV26-0625-a71f: from the batch's survey, its date and its identifier ([D-348](../decisions.md#phase-2-requirements-september-to-november-2026)). A batch with no single survey takes its station's code first, such as RIV07-1104-3f2a. |

## Pairs

The following 118 entries give one pair each, the riskiest first ([D-1032](../decisions.md#the-model-and-how-it-is-reviewed)). A pair whose concepts sit in two modules appears in the module that needs the pair most, and the other module lists it at the end of its page.

### P163: Survey and Batch (A109)

```mermaid
classDiagram
    class Batch {
        <<abstract>>
    }
    Survey "survey 0..1" -- "batches *" Batch
```

- Reading: A survey is shown on many batches: those whose sequences all lie in it. A batch is shown with the one survey that holds all its sequences, or with none.
- Rule: The one survey that holds every sequence of the batch, each sequence counted in a survey only when its capture time lies inside that survey's period ([D-609](../decisions.md#phase-2-requirements-september-to-november-2026)); none when the sequences share no survey or share several.
- Kind: derived association.
- Decisions:
  - [D-348](../decisions.md#phase-2-requirements-september-to-november-2026): Every record carries a UUID v7; a batch also shows a readable code from its survey, date and identifier.
  - [D-609](../decisions.md#phase-2-requirements-september-to-november-2026): A deployment may belong to several surveys; each survey counts only the nights inside its own period.
  - [D-785](../decisions.md#phase-2-requirements-september-to-november-2026): Both imports of the field register may ask which surveys their deployments join, a choice the coordinator may leave empty.

### P150: Person and FieldOfASequence (A91)

```mermaid
classDiagram
    Person "shownBy *" -- "fieldsShown *" FieldOfASequence : ShownField (association class)
```

- Reading: A coordinator shows the answers of some fields on purpose, each at one moment. A field is shown by several coordinators, and it leaves their review work.
- Kind: association class ShownField.
- Decisions:
  - [D-744](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator who is an expert sees answers before Final only on purpose; the field then leaves her review.
  - [D-782](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA records which Final fields a coordinator who is also an expert opened and never draws them for her random checks.
  - [D-787](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator who is also an expert opens answers one field at a time; each field she opens leaves her review work.
  - [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator who still must answer a sequence sees its answers only on purpose; her answers then close.

### P167: ConsensusRule and Person (A206)

```mermaid
classDiagram
    ConsensusRule "rulesSigned *" -- "signedBy 1" Person
```

- Reading: A rule version is signed by one coordinator. Version 1 holds PACHA's defaults, and the founder signs it when she founds the organisation (UC-46). A coordinator signs many rule versions.
- Decisions:
  - [D-699](../decisions.md#phase-2-requirements-september-to-november-2026): When another coordinator's version arrives first, PACHA shows it with who set it and when, and keeps her values.
  - [D-701](../decisions.md#phase-2-requirements-september-to-november-2026): Only a coordinator opens and changes the consensus rule.

### P42: ConsensusRule and ObservationField (A114)

```mermaid
classDiagram
    ConsensusRule "ruleVersions *" -- "fields *" ObservationField : FieldConsensusSetting (association class)
```

- Reading: A rule version holds the agreeing answers of each restricted field. A field restricted after a version was signed adds its first setting to the version in force, signed by the person who restricts the field (UC-43 V5). A later change makes a new version (UC-37). A restricted field takes its agreeing answers from each rule version.
- Kind: association class FieldConsensusSetting.
- Decisions:
  - [D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance.
  - [D-932](../decisions.md#phase-2-requirements-september-to-november-2026): A split keeps Final fields at the shared rank; kind and unit never change; range and tolerance are rule settings.
  - [D-955](../decisions.md#privacy-and-storage): For each restricted field the coordinators choose whether experts and specialists also see and answer it; agreeing answers set.

### P165: Organisation and ConsensusRule (A113)

```mermaid
classDiagram
    Organisation "organisation 1" -- "ruleVersions 1..* ordered" ConsensusRule
```

- Reading: An organisation has one or more versions of its consensus rule, the first with PACHA's defaults. A rule version belongs to one organisation.
- Decisions:
  - [D-200](../decisions.md#phase-2-requirements-september-to-november-2026): One consensus rule, applied to every batch and never defined per batch; association Consensus rule - Batch struck.
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-694](../decisions.md#phase-2-requirements-september-to-november-2026): Every computer replays answers, rule versions and calibrations in the order the cloud stamped them.
- Later decision, [D-1098](../decisions.md#design-points-fixed-before-the-code): Annotation's subscriber creates the default consensus rule of a new organisation from its founding record and keeps this link. The Organisation of Synchronisation and membership loses its list of identifiers.

### P232: ObservationField and PublishedPackage (A229)

```mermaid
classDiagram
    ObservationField "observationTags *" -- "packagesCarrying *" PublishedPackage
```

- Reading: An observation field is carried by many packages as an observation tag. A package carries many observation fields as observation tags.
- Decisions:
  - [D-1034](../decisions.md#phase-3-domain-modelling-november-2026): The completeness check of 6 November 2026 against the operations adds what the approved use cases need.

### P233: CardMedium and Answer (A230)

```mermaid
classDiagram
    CardMedium "pickedViews *" -- "pickedBy *" Answer
```

- Reading: A card medium may be picked by many answers. An answer that proposes a new individual keeps the views its expert picked.
- Decisions:
  - [D-1034](../decisions.md#phase-3-domain-modelling-november-2026): The completeness check of 6 November 2026 against the operations adds what the approved use cases need.

### P157: Person and MessageErasure (A99)

```mermaid
classDiagram
    Person "erasedBy 1" -- "erasures *" MessageErasure
```

- Reading: A coordinator erases the text of many messages. An erasure is made by one coordinator.
- Decisions:
  - [D-957](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator erases a message's text everywhere, with a reason; the mark 'mensaje eliminado' stays in its place.

### P168: Person and Calibration (A117)

```mermaid
classDiagram
    Person "acceptedBy 1" -- "calibrationsAccepted *" Calibration
```

- Reading: A coordinator accepts and signs many calibrations. A calibration is accepted by one coordinator.
- Decisions:
  - [D-712](../decisions.md#phase-2-requirements-september-to-november-2026): A calibration is made by hand and changes nothing until a coordinator accepts it; the Clock, off by default, may prepare one.

### P225: Organisation and ObservationField (A186)

```mermaid
classDiagram
    Organisation "organisation 1" -- "observationFields 3..*" ObservationField
```

- Reading: An organisation has many observation fields, at least the two fixed ones and the species field. Each observation field belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-223](../decisions.md#phase-2-requirements-september-to-november-2026): Each organisation defines its observation fields (species, sex, behaviour, others) and their values; UC-43 manages them.
  - [D-802](../decisions.md#phase-2-requirements-september-to-november-2026): 'Cuántos' (count) and 'Tipo de observación' belong to PACHA and stay fixed; organisations add their own fields beside them.
- Later decision, [D-1098](../decisions.md#design-points-fixed-before-the-code): Annotation's subscriber creates the default observation fields of a new organisation from its founding record and keeps this link. The Organisation of Synchronisation and membership loses its list of identifiers.

### P230: Organisation and TaxonomicGroup (A197)

```mermaid
classDiagram
    Organisation "organisation 1" -- "taxonomicGroups *" TaxonomicGroup
```

- Reading: An organisation has many taxonomic groups. Each taxonomic group belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-768](../decisions.md#phase-2-requirements-september-to-november-2026): An expert's or specialist's specialty is chosen from a standard list: taxonomic groups of the organisation's species list.

### P45: ConsensusRule and Calibration (A115)

```mermaid
classDiagram
    ConsensusRule "computedUnder 1" -- "calibrations *" Calibration
```

- Reading: A rule version has many calibrations computed under it. A calibration names the rule version it was computed under.
- Decisions:
  - [D-729](../decisions.md#phase-2-requirements-september-to-november-2026): When the rule changes during a calibration's review, PACHA computes it again under the rule in force.
  - [D-710](../decisions.md#phase-2-requirements-september-to-november-2026): Each calibration names the one it replaces; of two replacing the same one, the first to reach the cloud counts.

### P53: FieldValue and ModelPrecision (A128)

```mermaid
classDiagram
    FieldValue "value 1" -- "modelPrecisions *" ModelPrecision
```

- Reading: A value has many model precisions. A model precision is for one value.

### P158: CardMedium and Message (A101)

```mermaid
classDiagram
    CardMedium "pointsTo 0..1" -- "messages *" Message
```

- Reading: A message may point at one card medium. A card medium is pointed at by many messages.

### P02: ObservationField and FieldValue (A65)

```mermaid
classDiagram
    ObservationField "field 1" -- "values * ordered" FieldValue
```

- Reading: A list field has many values, in the order the organisation gives them, such as «Cría», «Juvenil», «Adulto». A value belongs to one field.
- Decisions:
  - [D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance.
  - [D-793](../decisions.md#phase-2-requirements-september-to-november-2026): The life stage's alpha is ordinal: «Cría» before «Juvenil» before «Adulto».

### P43: ConsensusRule and SpeciesGroup (A207)

```mermaid
classDiagram
    ConsensusRule "ruleVersions *" -- "speciesGroups *" SpeciesGroup : GroupConsensusSetting (association class)
```

- Reading: A rule version gives each species group an accepted rank. A species group has an accepted rank in each rule version.
- Kind: association class GroupConsensusSetting.
- Decisions:
  - [D-294](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator sets each species group's accepted rank; a species field Final there or finer lets the sequence complete.
  - [D-702](../decisions.md#phase-2-requirements-september-to-november-2026): The accepted rank of each species group decides when PACHA stops asking about a sequence, not how ranks are voted.

### P44: ConsensusRule and Species (A208)

```mermaid
classDiagram
    ConsensusRule "ruleVersions *" -- "species *" Species : SpeciesConsensusSetting (association class)
```

- Reading: A rule version gives species their threat categories and sensitive marks. A species has its categories and its mark in each rule version.
- Kind: association class SpeciesConsensusSetting.
- Decisions:
  - [D-946](../decisions.md#phase-2-requirements-september-to-november-2026): Threat categories and the list of sensitive species belong to the coordinators; an expert's species table only proposes.
  - [D-696](../decisions.md#consensus-and-review): A species the table lists as vulnerable or worse on the IUCN or Ecuador list stays sensitive; coordinators may add others.

### P59: Assignment over BatchAssignment, Escalation (G3)

```mermaid
classDiagram
    class Assignment {
        <<abstract>>
    }
    Assignment <|-- BatchAssignment
    Assignment <|-- Escalation
```

- Kind: generalisation, complete and disjoint.
- Reason: The two kinds are permanent and differ in associations, a batch against escalated fields and a doubt; one class would need an invariant to keep them apart.
- Decisions:
  - [D-174](../decisions.md#phase-2-requirements-september-to-november-2026): Escalation records the hand-off as a new assignment to the expert chosen; no new state is added.
  - [D-343](../decisions.md#phase-2-requirements-september-to-november-2026): Review happens only in review batches cut from the review queue of doubtful fields; escalation to a named person stays direct.

### P60: AssignmentClosing over HandBack, Reassignment, Cancellation (G4)

```mermaid
classDiagram
    class AssignmentClosing {
        <<abstract>>
    }
    AssignmentClosing <|-- HandBack
    AssignmentClosing <|-- Reassignment
    AssignmentClosing <|-- Cancellation
```

- Kind: generalisation, complete and disjoint.
- Reason: Each closing adds its own facts once: a fixed reason and a note, a reason and the new assignment, or a reason.
- Decisions:
  - [D-482](../decisions.md#phase-2-requirements-september-to-november-2026): A hand-back carries one of six reasons; the reason 'other' needs a note; any reason may carry one.
  - [D-544](../decisions.md#phase-2-requirements-september-to-november-2026): Replacing a person closes her assignment as Reassigned and issues a new one; each answer must name its assignment.
  - [D-520](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator may cancel one person's assignment, keeping or discarding her answers; the batch goes on.

### P22: Discard and Answer (A200)

```mermaid
classDiagram
    Discard "discards *" -- "discardedAnswers 1..*" Answer
```

- Reading: A discard stops one or more answers from counting. An answer keeps each discard that stopped it from counting.
- Decisions:
  - [D-509](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator may discard a complete batch's answers with a reason; the batch stays complete in the history.
  - [D-967](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator may discard a Complete assignment's answers for some fields or all, with her reason.

### P30: Batch and BatchAssignment (A7)

```mermaid
classDiagram
    class Batch {
        <<abstract>>
    }
    Batch "batch 1" -- "assignments *" BatchAssignment
```

- Reading: A batch has many assignments. A batch assignment is of one batch.
- Decisions:
  - [D-174](../decisions.md#phase-2-requirements-september-to-november-2026): Escalation records the hand-off as a new assignment to the expert chosen; no new state is added.
  - [D-518](../decisions.md#phase-2-requirements-september-to-november-2026): An assignment Issued or Being worked holds its batch; a held batch is not changed or deleted.
  - [D-167](../decisions.md#phase-2-requirements-september-to-november-2026): Complete is terminal for an assignment; rework is a new assignment; the old one keeps its record.

### P31: Assignment and AssignmentClosing (A201)

```mermaid
classDiagram
    class Assignment {
        <<abstract>>
    }
    class AssignmentClosing {
        <<abstract>>
    }
    Assignment "assignment 1" -- "closing 0..1" AssignmentClosing
```

- Reading: An assignment has one closing, or none while it is open or once it is complete. A closing ends one assignment.
- Decisions:
  - [D-346](../decisions.md#phase-2-requirements-september-to-november-2026): A hand-back closes the assignment as Handed back; the next person receives a new assignment.
  - [D-544](../decisions.md#phase-2-requirements-september-to-november-2026): Replacing a person closes her assignment as Reassigned and issues a new one; each answer must name its assignment.
  - [D-520](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator may cancel one person's assignment, keeping or discarding her answers; the batch goes on.

### P32: Reassignment and Assignment (A202)

```mermaid
classDiagram
    class Assignment {
        <<abstract>>
    }
    Reassignment "reassignment 0..1" -- "replacement 1" Assignment
```

- Reading: A reassignment issues one new assignment to the person named. An assignment replaces one reassigned assignment, or none.
- Decisions:
  - [D-544](../decisions.md#phase-2-requirements-september-to-november-2026): Replacing a person closes her assignment as Reassigned and issues a new one; each answer must name its assignment.

### P33: Escalation and FieldOfASequence (A94)

```mermaid
classDiagram
    Escalation "escalations *" -- "escalatedFields 1..*" FieldOfASequence
```

- Reading: An escalation holds one or more fields handed to its holder. A field may be escalated many times.
- Decisions:
  - [D-174](../decisions.md#phase-2-requirements-september-to-november-2026): Escalation records the hand-off as a new assignment to the expert chosen; no new state is added.
  - [D-995](../decisions.md#phase-2-requirements-september-to-november-2026): An expert may escalate a field after answering it, while the field is not Final.
  - [D-973](../decisions.md#phase-2-requirements-september-to-november-2026): An expert may escalate a field back to the person who escalated it to her, after a warning.

### P35: Message and MessageErasure (A203)

```mermaid
classDiagram
    Message "message 1" -- "erasure 0..1" MessageErasure
```

- Reading: A message has one erasure, or none. An erasure erases one message's text.
- Decisions:
  - [D-957](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator erases a message's text everywhere, with a reason; the mark 'mensaje eliminado' stays in its place.

### P143: Person and TaxonomicGroup (A68)

```mermaid
classDiagram
    Person "specialists *" -- "specialties *" TaxonomicGroup
```

- Reading: An expert or a specialist has one or several taxonomic groups as her specialty. A taxonomic group is the specialty of many experts and specialists.
- Decisions:
  - [D-768](../decisions.md#phase-2-requirements-september-to-november-2026): An expert's or specialist's specialty is chosen from a standard list: taxonomic groups of the organisation's species list.

### P151: AnnotationBatch and Sequence (A6)

```mermaid
classDiagram
    AnnotationBatch "batches *" -- "sequences *" Sequence
```

- Reading: An annotation batch holds many sequences. A sequence is in several annotation batches over time, held by one open batch at most.
- Derivation: `self.memberships.sequence`
- Kind: derived association.
- Decisions:
  - [D-334](../decisions.md#phase-2-requirements-september-to-november-2026): Batch - Sequence (A6) is many-to-many, and the definitive conceptual model records it so.
  - [D-493](../decisions.md#phase-2-requirements-september-to-november-2026): Only one open annotation batch holds a sequence at a time.
  - [D-494](../decisions.md#phase-2-requirements-september-to-november-2026): A batch frees each sequence once it is complete; a batch is open until complete, cancelled or deleted.

### P160: PrioritisedSet and Sequence (A106)

```mermaid
classDiagram
    PrioritisedSet "prioritisedSets *" -- "sequences 1..* ordered" Sequence
```

- Reading: A prioritised set holds its sequences in the order released. A sequence may be in several released sets.
- Decisions:
  - [D-868](../decisions.md#phase-2-requirements-september-to-november-2026): A released prioritised set is kept, in order, with its ranking model, releaser and date, until cut into batches.
  - [D-533](../decisions.md#phase-2-requirements-september-to-november-2026): A batch cut from a released set records each sequence's rank; its priority is the best of its own sequences' ranks.

### P174: ObservationField and Model (A210)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    ObservationField "currentJobs *" -- "currentModel 0..1" Model
```

- Reading: A job has at most one current model, and it remembers each model it had with the period in which it was current. A model is the current model of several jobs, or of none.
- Kind: analysis pattern: Temporal.
- Decisions:
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.
  - [D-206](../decisions.md#phase-2-requirements-september-to-november-2026): Deploy the model becomes Set the current model; the state Active becomes Current; the replaced model becomes Superseded.
  - [D-851](../decisions.md#phase-2-requirements-september-to-november-2026): An imported public model may be put in use before any test, marked 'sin probar'; it never labels anything by itself.

### P175: ObservationField and Model (A211)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    ObservationField "comparedJob 0..1" -- "comparisonModel 0..1" Model
```

- Reading: The species field may have one comparison model beside its current one. A model is the comparison model of one job, or of none.
- Decisions:
  - [D-306](../decisions.md#phase-2-requirements-september-to-november-2026): An expert may set one comparison model beside the current species model; PACHA runs both on every sequence.
  - [D-938](../decisions.md#phase-2-requirements-september-to-november-2026): The species program has no vote of its own; its guess counts only through people who accept it.

### P182: Batch and InferenceRun (A10)

```mermaid
classDiagram
    class Batch {
        <<abstract>>
    }
    Batch "batch 0..1" -- "inferenceRuns *" InferenceRun
```

- Reading: A batch may be run many times. An inference run reads one batch, or other things instead: deployments, a survey or a card.
- Decisions:
  - [D-394](../decisions.md#phase-2-requirements-september-to-november-2026): Run inference covers deployments, a survey or batches; a busy computer queues the new run.
  - [D-325](../decisions.md#phase-2-requirements-september-to-november-2026): Run inference starts from what to classify: cards, deployments, a survey or batches; a version never uses the model level.

### P191: FieldValue and CropPrediction (A149)

```mermaid
classDiagram
    FieldValue "peopleAnswer 0..1" -- "predictionsAnswered *" CropPrediction
```

- Reading: A value is the people's answer of many crop predictions. A crop prediction keeps the people's answer for its crop, or none.
- Decisions:
  - [D-829](../decisions.md#phase-2-requirements-september-to-november-2026): The evaluation keeps every prediction (crop, five most probable categories, people's answer); C15 stays for training runs.

### P195: AcceptanceTarget and Species (A224)

```mermaid
classDiagram
    AcceptanceTarget "speciesMinimums *" -- "species 0..1" Species
```

- Reading: A target version may name one species, whose minimum of test tracks for the F1 test it raises. A species has its own minimums over time.
- Decisions:
  - [D-964](../decisions.md#phase-2-requirements-september-to-november-2026): The minimum is 55 test animals, a setting the expert may raise for harder species.

### P05: SpeciesGroup and Species (A67)

```mermaid
classDiagram
    SpeciesGroup "group 0..1" -- "species *" Species
```

The following points give the reading of the pair and the decisions behind it:

- Reading: A species group holds many species. A species belongs to one species group, or to none until the coordinator places it. She places it with a version of the consensus rule, which gives each group its species.
- Decisions:
  - [D-294](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator sets each species group's accepted rank; a species field Final there or finer lets the sequence complete.
  - [D-715](../decisions.md#phase-2-requirements-september-to-november-2026): A species answer counts at its author's reliability for the species group; any other answer at her reliability for the field.
  - [D-702](../decisions.md#phase-2-requirements-september-to-november-2026): The accepted rank of each species group decides when PACHA stops asking about a sequence, not how ranks are voted.
  - [D-695](../decisions.md#phase-2-requirements-september-to-november-2026): A person with no learned reliability for a species group counts at her role's average in the last calibration, or at the starting value before any.
  - [D-722](../decisions.md#phase-2-requirements-september-to-november-2026): The pull toward the role's average never becomes total; it is estimated once for annotators and once for experts.

### P137: Sequence and Track (A58)

```mermaid
classDiagram
    Sequence "sequence 1" -- "tracks *" Track
```

- Reading: A sequence has many tracks, or none when it is blank. A track belongs to one sequence.
- Decisions:
  - [D-288](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator labels tracks: each animal the detector finds and the tracker follows is one track in a sequence.

### P138: BoundingBox and CardMedium (A14)

```mermaid
classDiagram
    BoundingBox "boundingBoxes *" -- "medium 1" CardMedium
```

- Reading: A box is drawn on one card medium. A card medium has many boxes, or none.
- Decisions:
  - [D-208](../decisions.md#phase-2-requirements-september-to-november-2026): An observation is recorded at event level, the sequence, one per animal; a bounding box at media level.

### P140: Observation and NotPublicMark (A61)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    Observation "setBy 0..1" -- "marksSet *" NotPublicMark
```

- Reading: An answer that holds a person or a vehicle sets a mark on every medium of its sequence; a proposal sets one on the medium it was made on. A mark is set by one answer or proposal, and stays when that answer is discarded. The detector's check of a photo brought from outside sets the mark with no observation (UC-49 Create step 2).
- Decisions:
  - [D-883](../decisions.md#phase-2-requirements-september-to-november-2026): The mark «no público» is a record of its own: any person or vehicle answer or proposal sets it; coordinators lift it.
  - [D-966](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator's signed lift of the mark not public overrides earlier proposals; a later answer or proposal sets it again.

### P144: Person and ThreatCategoryProposal (A70)

```mermaid
classDiagram
    Person "proposedBy 1" -- "proposalsMade *" ThreatCategoryProposal
```

- Reading: The person who gives or changes the species table makes many proposals. A proposal is made by one person.
- Decisions:
  - [D-946](../decisions.md#phase-2-requirements-september-to-november-2026): Threat categories and the list of sensitive species belong to the coordinators; an expert's species table only proposes.

### P145: Media and ReferencePhoto (A76)

```mermaid
classDiagram
    class Media {
        <<abstract>>
    }
    Media "medium 1" -- "referenceUses *" ReferencePhoto
```

- Reading: A medium serves as several reference photos. A reference photo is one medium.
- Decisions:
  - [D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49).

### P148: Sequence and FieldOfASequence (A81)

```mermaid
classDiagram
    Sequence "sequence 1" -- "fields *" FieldOfASequence
```

- Reading: A sequence has many fields of a sequence, one per field and track. A field of a sequence belongs to one sequence.
- Decisions:
  - [D-254](../decisions.md#phase-2-requirements-september-to-november-2026): The consensus rule applies to each observation field apart; each field of a sequence has its own state.
  - [D-269](../decisions.md#consensus-and-review): Final belongs to one field of a sequence; a sequence is complete once every field its batch asks is Final.

### P152: Assignment and Person (A8)

```mermaid
classDiagram
    class Assignment {
        <<abstract>>
    }
    Assignment "assignments *" -- "holder 1" Person
```

- Reading: An assignment has one holder, the person who works it. A person holds many assignments.
- Decisions:
  - [D-343](../decisions.md#phase-2-requirements-september-to-november-2026): Review happens only in review batches cut from the review queue of doubtful fields; escalation to a named person stays direct.
  - [D-174](../decisions.md#phase-2-requirements-september-to-november-2026): Escalation records the hand-off as a new assignment to the expert chosen; no new state is added.

### P153: Assignment and Person (A25)

```mermaid
classDiagram
    class Assignment {
        <<abstract>>
    }
    Assignment "issued *" -- "assignedBy 1" Person
```

- Reading: An assignment is issued by one person: a coordinator, the escalating expert, or the holder taking a batch. A person has issued many assignments.
- Decisions:
  - [D-207](../decisions.md#phase-2-requirements-september-to-november-2026): Annotator becomes Person; associations record who assigned, who trained, who imported and who accepted.
  - [D-174](../decisions.md#phase-2-requirements-september-to-november-2026): Escalation records the hand-off as a new assignment to the expert chosen; no new state is added.

### P155: Person and Message (A97)

```mermaid
classDiagram
    Person "author 1" -- "messagesWritten *" Message
```

- Reading: A person writes many messages. A message has one author.
- Decisions:
  - [D-271](../decisions.md#phase-2-requirements-september-to-november-2026): Each sequence has a conversation of dated, signed messages; a flag's or escalation's doubt is its first message.
  - [D-275](../decisions.md#phase-2-requirements-september-to-november-2026): The conversation belongs to experts, specialists and coordinators; an annotator writes only her flag's doubt.

### P161: Model and PrioritisedSet (A107)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "rankedBy 1" -- "setsRanked *" PrioritisedSet
```

- Reading: A model ranks many sets. A set keeps the model that ranked it; a newer current model does not change it.
- Decisions:
  - [D-868](../decisions.md#phase-2-requirements-september-to-november-2026): A released prioritised set is kept, in order, with its ranking model, releaser and date, until cut into batches.

### P162: Person and PrioritisedSet (A108)

```mermaid
classDiagram
    Person "releasedBy 1" -- "setsReleased *" PrioritisedSet
```

- Reading: An expert releases many sets. A set is released by one expert.
- Decisions:
  - [D-868](../decisions.md#phase-2-requirements-september-to-november-2026): A released prioritised set is kept, in order, with its ranking model, releaser and date, until cut into batches.
  - [D-1013](../decisions.md#phase-2-requirements-september-to-november-2026): An expert releases each prioritised set; until one does, no batch has a priority.

### P170: Person and Reliability (A120)

```mermaid
classDiagram
    class Reliability {
        <<abstract>>
    }
    Person "person 1" -- "reliabilities *" Reliability
```

- Reading: A person has a reliability per species group and per field in each calibration. A reliability is of one person.
- Decisions:
  - [D-723](../decisions.md#phase-2-requirements-september-to-november-2026): One reliability per person and field and one per person and species group; the two tables are kept apart.
  - [D-715](../decisions.md#phase-2-requirements-september-to-november-2026): A species answer counts at its author's reliability for the species group; any other answer at her reliability for the field.

### P172: Model and ModelPrecision (A127)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "model 1" -- "precisions *" ModelPrecision
```

- Reading: A model has a precision per value in each calibration. A model precision is of one model.
- Decisions:
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.

### P226: Organisation and SpeciesGroup (A187)

```mermaid
classDiagram
    Organisation "organisation 1" -- "speciesGroups *" SpeciesGroup
```

- Reading: An organisation has many species groups. Each species group belongs to one organisation.
- Decisions:
  - [D-776](../decisions.md#phase-2-requirements-september-to-november-2026): A person's organisations are kept apart on her computer: own data, synchronisation, role, display name and key in each.
  - [D-294](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator sets each species group's accepted rank; a species field Final there or finer lets the sequence complete.

### P06: Species and TaxonomicGroup (A196)

```mermaid
classDiagram
    Species "species [rank: TaxonRank] *" -- "taxonomicGroup 0..1" TaxonomicGroup
```

- Reading: For each rank, a species belongs to one taxonomic group, or to none when its table leaves that column empty. A taxonomic group holds many species.
- Decisions:
  - [D-293](../decisions.md#phase-2-requirements-september-to-november-2026): The species field becomes Final at the finest rank the answers support; an answer counts at its rank and above.
  - [D-768](../decisions.md#phase-2-requirements-september-to-november-2026): An expert's or specialist's specialty is chosen from a standard list: taxonomic groups of the organisation's species list.

### P57: FieldValue over Species (G2)

```mermaid
classDiagram
    FieldValue <|-- Species
```

- Kind: generalisation, incomplete and disjoint.
- Reason: A species is permanently a value of the species field and has properties no other value has (rank, taxonomy, threat categories). Incomplete: most values are plain field values.
- Decisions:
  - [D-221](../decisions.md#phase-2-requirements-september-to-november-2026): The organisation configures its own species list through a use case; strike S5 (Taxon) is reopened.
  - [D-293](../decisions.md#phase-2-requirements-september-to-november-2026): The species field becomes Final at the finest rank the answers support; an answer counts at its rank and above.
  - [D-946](../decisions.md#phase-2-requirements-september-to-november-2026): Threat categories and the list of sensitive species belong to the coordinators; an expert's species table only proposes.

### P58: Batch over AnnotationBatch, ReviewBatch (G1)

```mermaid
classDiagram
    class Batch {
        <<abstract>>
    }
    Batch <|-- AnnotationBatch
    Batch <|-- ReviewBatch
```

- Kind: generalisation, complete and disjoint.
- Reason: The two kinds are permanent and differ in associations (whole sequences with asked fields, against doubtful fields), so a kind attribute would leave half the links empty.
- Decisions:
  - [D-343](../decisions.md#phase-2-requirements-september-to-november-2026): Review happens only in review batches cut from the review queue of doubtful fields; escalation to a named person stays direct.
  - [D-493](../decisions.md#phase-2-requirements-september-to-november-2026): Only one open annotation batch holds a sequence at a time.
  - [D-507](../decisions.md#phase-2-requirements-september-to-november-2026): The reason of a doubt and its field are filters of a review partition; review batches are sized in doubtful fields.

### P139: Media and NotPublicMark (A60)

```mermaid
classDiagram
    class Media {
        <<abstract>>
    }
    Media "medium 1" -- "notPublicMarks *" NotPublicMark
```

- Reading: A medium carries many not-public marks over time. A mark lies on one medium.
- Decisions:
  - [D-883](../decisions.md#phase-2-requirements-september-to-november-2026): The mark «no público» is a record of its own: any person or vehicle answer or proposal sets it; coordinators lift it.

### P154: Sequence and Message (A96)

```mermaid
classDiagram
    Sequence "sequence 1" -- "conversation * ordered" Message
```

- Reading: A sequence has a conversation: its messages in the order written. A message is in the conversation of one sequence.
- Derivation: `self.fields.messages->sortedBy(m | m.writtenAt)->asOrderedSet()`
- Kind: derived association.
- Decisions:
  - [D-271](../decisions.md#phase-2-requirements-september-to-november-2026): Each sequence has a conversation of dated, signed messages; a flag's or escalation's doubt is its first message.

### P176: Model and FieldValue (A134)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Model "mappingModels [modelCategory: String] *" -- "mappedValue 0..1" FieldValue
```

- Reading: For one of its own category names, a model maps to one field value, or to none. A field value is the mapping of many models' categories.
- Decisions:
  - [D-922](../decisions.md#phase-2-requirements-september-to-november-2026): At import PACHA asks whether the model learned from the organisation's photos, which version and part; a mapping may change later.
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.
  - [D-869](../decisions.md#phase-2-requirements-september-to-november-2026): Ranking by a species the model does not know uses the species' nearest group among its categories.

### P01: Track and BoundingBox (A59)

```mermaid
classDiagram
    Track "track 1" -- "boundingBoxes *" BoundingBox
```

- Reading: A track has many boxes across the media of its sequence. A box belongs to one track.
- Derivation: `self.observation.fieldOfASequence.track`
- Kind: derived association.
- Decisions:
  - [D-687](../decisions.md#phase-2-requirements-september-to-november-2026): An observation's box on each frame is the weighted median of each side of the matched boxes people drew.
  - [D-469](../decisions.md#phase-2-requirements-september-to-november-2026): PACHA fills a track between an animal's boxes with a filling model (EdgeTAM); a box records how it was made.

### P07: Species and ThreatCategoryProposal (A69)

```mermaid
classDiagram
    Species "species 1" -- "proposals *" ThreatCategoryProposal
```

- Reading: A species has many threat category proposals. A proposal concerns one species.
- Decisions:
  - [D-946](../decisions.md#phase-2-requirements-september-to-november-2026): Threat categories and the list of sensitive species belong to the coordinators; an expert's species table only proposes.

### P09: Species and Individual (A72)

```mermaid
classDiagram
    Species "species 1" -- "individuals *" Individual
```

- Reading: A species identified individually has many individuals in the catalogue. An individual belongs to one species.
- Decisions:
  - [D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49).
  - [D-450](../decisions.md#phase-2-requirements-september-to-november-2026): Candidate individuals show those seen at the station first; each shows its characteristics; one individual per track per sequence.

### P10: Species and Characteristic (A73)

```mermaid
classDiagram
    Species "species 1" -- "characteristics *" Characteristic
```

- Reading: A species has a list of characteristics. A characteristic belongs to the list of one species.
- Decisions:
  - [D-983](../decisions.md#phase-2-requirements-september-to-november-2026): Experts keep each species' list of characteristics for telling individuals apart, each change signed by its author.

### P12: Individual and ReferencePhoto (A75)

```mermaid
classDiagram
    Individual "individual 1" -- "referencePhotos *" ReferencePhoto
```

- Reading: An individual has many reference photos. A reference photo shows one individual.
- Decisions:
  - [D-284](../decisions.md#phase-2-requirements-september-to-november-2026): Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos and sightings (UC-49).

### P13: Individual and Merge (A77)

```mermaid
classDiagram
    Individual "kept 1" -- "mergesKept *" Merge
```

- Reading: An individual keeps its code through many merges. A merge keeps one individual.
- Kind: analysis pattern: Object joining: superseding.
- Decisions:
  - [D-1015](../decisions.md#phase-2-requirements-september-to-november-2026): An expert can undo a merge of two individuals; both codes return and the merge stays in the history.

### P14: Individual and Merge (A78)

```mermaid
classDiagram
    Individual "absorbed 1" -- "mergesAbsorbed *" Merge
```

- Reading: An individual is absorbed by a merge, again after an undo. A merge absorbs one individual.
- Kind: analysis pattern: Object joining: undoing a join.
- Decisions:
  - [D-1015](../decisions.md#phase-2-requirements-september-to-november-2026): An expert can undo a merge of two individuals; both codes return and the merge stays in the history.

### P16: FieldOfASequence and Observation (A80)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    FieldOfASequence "fieldOfASequence 1" -- "observations *" Observation
```

- Reading: A field of a sequence has many observations: answers and proposals. An observation classifies one field of a sequence.
- Decisions:
  - [D-254](../decisions.md#phase-2-requirements-september-to-november-2026): The consensus rule applies to each observation field apart; each field of a sequence has its own state.
  - [D-459](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator answers field by field, animal by animal; each value records whether it accepted a proposal and from which model.
  - [D-269](../decisions.md#consensus-and-review): Final belongs to one field of a sequence; a sequence is complete once every field its batch asks is Final.

### P17: ObservationField and FieldOfASequence (A82)

```mermaid
classDiagram
    ObservationField "field 1" -- "fieldsOfSequences *" FieldOfASequence
```

- Reading: An observation field has a field of a sequence on many sequences. A field of a sequence is of one observation field.
- Decisions:
  - [D-254](../decisions.md#phase-2-requirements-september-to-november-2026): The consensus rule applies to each observation field apart; each field of a sequence has its own state.

### P25: Observation and BehaviourSpan (A88)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    Observation "observation 1" -- "spans *" BehaviourSpan
```

- Reading: An answer of a field with time ranges has many spans. A span belongs to one answer.
- Decisions:
  - [D-689](../decisions.md#phase-2-requirements-september-to-november-2026): Spans of one behaviour overlapping by half become one span, from the weighted medians of their starts and ends.
  - [D-804](../decisions.md#phase-2-requirements-september-to-november-2026): A new field takes one answer per animal or time ranges along the track, as its creator chooses.

### P26: FieldValue and BehaviourSpan (A89)

```mermaid
classDiagram
    FieldValue "value 1" -- "spans *" BehaviourSpan
```

- Reading: A behaviour value is marked by many spans. A span marks one value.
- Decisions:
  - [D-688](../decisions.md#phase-2-requirements-september-to-november-2026): A behaviour answered with several values votes value by value; a value added later gets no votes from earlier answers.

### P27: BoundingBox and Observation (A13)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    BoundingBox "boundingBoxes *" -- "observation 1" Observation
```

- Reading: A box belongs to one observation: the answer or proposal, on a field answered per animal, with which its author drew or fixed it. An observation has many boxes, or none.
- Decisions:
  - [D-687](../decisions.md#phase-2-requirements-september-to-november-2026): An observation's box on each frame is the weighted median of each side of the matched boxes people drew.

### P28: AnnotationBatch and ObservationField (A92)

```mermaid
classDiagram
    AnnotationBatch "askingBatches *" -- "askedFields 1..*" ObservationField
```

- Reading: An annotation batch asks at least one field, chosen by the coordinator. A field is asked by many batches.
- Decisions:
  - [D-499](../decisions.md#phase-2-requirements-september-to-november-2026): The coordinator always chooses the fields a batch asks, at least one; no field is marked by default.
  - [D-502](../decisions.md#phase-2-requirements-september-to-november-2026): A batch asks each sequence only the fields not yet Final there; a field Final everywhere cannot be asked.
  - [D-510](../decisions.md#phase-2-requirements-september-to-november-2026): A batch asking a field that depends on the species also asks the species where it is not Final.

### P29: ReviewBatch and FieldOfASequence (A93)

```mermaid
classDiagram
    ReviewBatch "reviewBatches *" -- "fields 1..*" FieldOfASequence : HeldField (association class)
```

- Reading: A review batch holds doubtful fields. A field is held by many review batches over time, by one open batch at most outside the experts' check.
- Kind: association class HeldField.
- Decisions:
  - [D-343](../decisions.md#phase-2-requirements-september-to-november-2026): Review happens only in review batches cut from the review queue of doubtful fields; escalation to a named person stays direct.
  - [D-507](../decisions.md#phase-2-requirements-september-to-november-2026): The reason of a doubt and its field are filters of a review partition; review batches are sized in doubtful fields.
  - [D-517](../decisions.md#phase-2-requirements-september-to-november-2026): UC-06 approved: review batches do not overlap; a split or merge ends the batches it came from, as deleted.

### P34: FieldOfASequence and Message (A95)

```mermaid
classDiagram
    FieldOfASequence "fieldOfASequence 1" -- "messages *" Message
```

- Reading: A field of a sequence has many messages. A message concerns one field of a sequence.
- Decisions:
  - [D-276](../decisions.md#phase-2-requirements-september-to-november-2026): Each message names the observation field it concerns; a reply concerns the field of the message it answers.
  - [D-749](../decisions.md#phase-2-requirements-september-to-november-2026): A flag names one field of one animal; she answers each doubtful field blind.

### P39: FieldOfASequence and ReviewQueueEntry (A104)

```mermaid
classDiagram
    FieldOfASequence "fieldOfASequence 1" -- "queueEntries *" ReviewQueueEntry
```

- Reading: A doubtful field has one queue entry per reason that sent it. A queue entry concerns one field of a sequence.
- Decisions:
  - [D-734](../decisions.md#phase-2-requirements-september-to-november-2026): A field reaches a review batch with one of its reasons, shown to the expert; 'Comprobación al azar' is one.
  - [D-343](../decisions.md#phase-2-requirements-september-to-november-2026): Review happens only in review batches cut from the review queue of doubtful fields; escalation to a named person stays direct.

### P41: ConsensusRule and itself (A205)

```mermaid
classDiagram
    ConsensusRule "replaces 0..1" -- "replacedBy 0..1" ConsensusRule
```

- Reading: A rule version replaces the version before it, if there is one, and PACHA shows the values it replaced. A rule version is replaced by at most one; a later change over the same version stays only in the history.
- Kind: analysis pattern: History: superseding versions.
- Decisions:
  - [D-698](../decisions.md#phase-2-requirements-september-to-november-2026): Of two changes of the rule over the same version, the first to reach the cloud counts; the other stays, not counted.
  - [D-694](../decisions.md#phase-2-requirements-september-to-november-2026): Every computer replays answers, rule versions and calibrations in the order the cloud stamped them.

### P47: Calibration and Reliability (A119)

```mermaid
classDiagram
    class Reliability {
        <<abstract>>
    }
    Calibration "calibration 1" -- "reliabilities *" Reliability
```

- Reading: A calibration sets many reliabilities. A reliability belongs to one calibration.
- Decisions:
  - [D-723](../decisions.md#phase-2-requirements-september-to-november-2026): One reliability per person and field and one per person and species group; the two tables are kept apart.

### P50: Calibration and RoleAverage (A123)

```mermaid
classDiagram
    Calibration "calibration [role: Role] 1" -- "roleAverage 0..1" RoleAverage
```

- Reading: For each role, a calibration estimates at most one average. A role average belongs to one calibration.
- Decisions:
  - [D-714](../decisions.md#phase-2-requirements-september-to-november-2026): A learned reliability starts at its role's starting value and moves toward the person's record of checked answers.
  - [D-722](../decisions.md#phase-2-requirements-september-to-november-2026): The pull toward the role's average never becomes total; it is estimated once for annotators and once for experts.

### P52: Calibration and ModelPrecision (A126)

```mermaid
classDiagram
    Calibration "calibration 1" -- "modelPrecisions *" ModelPrecision
```

- Reading: A calibration learns many model precisions. A model precision belongs to one calibration.
- Decisions:
  - [D-852](../decisions.md#consensus-and-review): One model in use per job: detector, species model, one per other field; a suggestion counts only once accepted.

### P54: Audit and AuditDisagreement (A129)

```mermaid
classDiagram
    Audit "audit 1" -- "disagreements *" AuditDisagreement
```

- Reading: An audit finds many disagreements. A disagreement is found by one audit.
- Decisions:
  - [D-739](../decisions.md#phase-2-requirements-september-to-november-2026): The audit sends a field to experts when MACE or the hierarchical model favours another value above 70%.

### P55: FieldOfASequence and AuditDisagreement (A130)

```mermaid
classDiagram
    FieldOfASequence "fieldOfASequence 1" -- "auditDisagreements *" AuditDisagreement
```

- Reading: A field may be disputed by many audits. A disagreement concerns one field of a sequence.
- Decisions:
  - [D-739](../decisions.md#phase-2-requirements-september-to-november-2026): The audit sends a field to experts when MACE or the hierarchical model favours another value above 70%.

### P56: FieldValue and AuditDisagreement (A131)

```mermaid
classDiagram
    FieldValue "preferredValue 1" -- "auditDisagreements *" AuditDisagreement
```

- Reading: A value is preferred by many audit disagreements. A disagreement names the value the audit model is surer of.
- Decisions:
  - [D-739](../decisions.md#phase-2-requirements-september-to-november-2026): The audit sends a field to experts when MACE or the hierarchical model favours another value above 70%.

### P141: Person and NotPublicMark (A62)

```mermaid
classDiagram
    Person "liftedBy 0..1" -- "marksLifted *" NotPublicMark
```

- Reading: A coordinator lifts many marks. A mark is lifted by one coordinator, or by nobody.
- Decisions:
  - [D-966](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator's signed lift of the mark not public overrides earlier proposals; a later answer or proposal sets it again.
  - [D-883](../decisions.md#phase-2-requirements-september-to-november-2026): The mark «no público» is a record of its own: any person or vehicle answer or proposal sets it; coordinators lift it.

### P146: Person and Answer (A11)

```mermaid
classDiagram
    Person "classifiedBy 1" -- "observations *" Answer
```

- Reading: A person has classified many answers. An answer is classified by one person.
- Decisions:
  - [D-207](../decisions.md#phase-2-requirements-september-to-november-2026): Annotator becomes Person; associations record who assigned, who trained, who imported and who accepted.

### P147: Sequence and Observation (A12)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    Sequence "sequence 1" -- "observations *" Observation
```

- Reading: A sequence has many observations. An observation is about one sequence.
- Derivation: `self.fieldOfASequence.sequence`
- Kind: derived association.
- Decisions:
  - [D-254](../decisions.md#phase-2-requirements-september-to-november-2026): The consensus rule applies to each observation field apart; each field of a sequence has its own state.
  - [D-269](../decisions.md#consensus-and-review): Final belongs to one field of a sequence; a sequence is complete once every field its batch asks is Final.

### P149: Answer and Proposal (A90)

```mermaid
classDiagram
    Answer "acceptingAnswers *" -- "acceptedProposals *" Proposal
```

- Reading: An answer names each proposal it accepted, one for each value it took from a model; a value she chose herself names none. A proposal is accepted by many answers, or by none.
- Decisions:
  - [D-459](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator answers field by field, animal by animal; each value records whether it accepted a proposal and from which model.
  - [D-783](../decisions.md#phase-2-requirements-september-to-november-2026): An answer accepting a model's proposal weighs like a species the person chose, by her reliability.
  - [D-938](../decisions.md#phase-2-requirements-september-to-november-2026): The species program has no vote of its own; its guess counts only through people who accept it.

### P156: Person and Message (A98)

```mermaid
classDiagram
    Person "addressedTo 0..1" -- "messagesReceived *" Message
```

- Reading: A person receives many messages addressed to her. A message is addressed to one person, such as the expert an escalation names, or to none.
- Decisions:
  - [D-271](../decisions.md#phase-2-requirements-september-to-november-2026): Each sequence has a conversation of dated, signed messages; a flag's or escalation's doubt is its first message.

### P159: Person and ReviewQueueEntry (A105)

```mermaid
classDiagram
    Person "raisedBy 0..1" -- "doubtsRaised *" ReviewQueueEntry
```

- Reading: An expert raises doubts from an analysis. A queue entry is raised by one expert, or by PACHA.
- Decisions:
  - [D-1014](../decisions.md#phase-2-requirements-september-to-november-2026): An expert's doubt raised in an analysis sends a field not yet Final to the other experts, with her doubt.

### P169: Audit and Person (A118)

```mermaid
classDiagram
    Audit "flaggedIn *" -- "flaggedAnnotators *" Person
```

- Reading: An audit flags annotators who agree with the experts far more often than others. An annotator may be flagged by many audits.
- Decisions:
  - [D-960](../decisions.md#phase-2-requirements-september-to-november-2026): The calibration flags annotators who agree with the experts far more often than others.

### P180: Proposal and Model (A15)

```mermaid
classDiagram
    class Model {
        <<abstract>>
    }
    Proposal "observations *" -- "proposedBy 1" Model
```

- Reading: A proposal is made by one model. A model makes many proposals.
- Decisions:
  - [D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026): Inference writes every proposal with its probability; the confidence threshold is a view setting that ships with the model.

### P181: InferenceRun and Proposal (A17)

```mermaid
classDiagram
    InferenceRun "inferenceRun 1" -- "observations *" Proposal
```

- Reading: A run writes many proposals, or none when it failed. A proposal comes from one inference run.
- Decisions:
  - [D-142](../decisions.md#phase-11-the-business-model-august-to-september-2026): Train the model and Run inference gain a failure ending; a failed run records why.
  - [D-926](../decisions.md#phase-2-requirements-september-to-november-2026): When two results of one model version reach a sequence, the earliest counts and the later stays in the history.

### P207: RetrainingScope and ObservationField (A166)

```mermaid
classDiagram
    RetrainingScope "retrainingScopes *" -- "targetFields *" ObservationField
```

- Reading: A scope may name the target fields of the next version. A field is named by many scopes.
- Decisions:
  - [D-845](../decisions.md#phase-2-requirements-september-to-november-2026): A retraining request is a stored, signed record (who, when, summary, scope) with three states.
  - [D-555](../decisions.md#phase-2-requirements-september-to-november-2026): Each dataset version has target fields, one or several; the other fields it carries ride along, not checked.

### P03: FieldValue and itself (A198)

```mermaid
classDiagram
    FieldValue "replacedValues *" -- "replacingValues *" FieldValue
```

- Reading: A value a split or a merge adds replaces one or several retired values. A retired value is replaced by the values a split or a merge adds.
- Kind: analysis pattern: Object joining: superseding.
- Decisions:
  - [D-932](../decisions.md#phase-2-requirements-september-to-november-2026): A split keeps Final fields at the shared rank; kind and unit never change; range and tolerance are rule settings.
  - [D-991](../decisions.md#phase-2-requirements-september-to-november-2026): The audit of UC-38 to UC-44: in a merge of values, the new value takes the threat category and the sensitive mark of the most threatened merged value.

### P08: ThreatCategoryProposal and ConsensusRule (A209)

```mermaid
classDiagram
    ThreatCategoryProposal "acceptedProposals *" -- "acceptedIn 0..1" ConsensusRule
```

- Reading: A proposal is taken into one rule version once a coordinator accepts it, or into none. A rule version takes in many accepted proposals.
- Decisions:
  - [D-946](../decisions.md#phase-2-requirements-september-to-november-2026): Threat categories and the list of sensitive species belong to the coordinators; an expert's species table only proposes.

### P20: FieldOfASequence and Individual (A199)

```mermaid
classDiagram
    FieldOfASequence "finalFor *" -- "finalIndividual 0..1" Individual
```

- Reading: An individual field that is Final names one individual, or none when it is Final as unknown. An individual is the Final answer of many fields.
- Rule: The individual the consensus rule reaches over the current counted answers while the individual field is Final
- Kind: derived association.
- Decisions:
  - [D-286](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator proposes the individual and experts confirm it; the field becomes Final only after the species field.
  - [D-450](../decisions.md#phase-2-requirements-september-to-november-2026): Candidate individuals show those seen at the station first; each shows its characteristics; one individual per track per sequence.

### P38: Escalation and Message (A103)

```mermaid
classDiagram
    Escalation "escalation 0..1" -- "doubts *" Message
```

- Reading: An escalation carries one doubt message for each field its expert escalated; an escalation issued to a replacement carries none (UC-19 E10). A message is the doubt of one escalation, or of none.
- Decisions:
  - [D-271](../decisions.md#phase-2-requirements-september-to-november-2026): Each sequence has a conversation of dated, signed messages; a flag's or escalation's doubt is its first message.
  - [D-174](../decisions.md#phase-2-requirements-september-to-november-2026): Escalation records the hand-off as a new assignment to the expert chosen; no new state is added.

### P46: Calibration and itself (A116)

```mermaid
classDiagram
    Calibration "replaced 0..1" -- "replacement 0..1" Calibration
```

- Reading: A calibration names the one it replaces, or none if it is the first. A calibration is replaced by at most one; of two replacing the same one, the later stays only in the history.
- Kind: analysis pattern: History: superseding versions.
- Decisions:
  - [D-710](../decisions.md#phase-2-requirements-september-to-november-2026): Each calibration names the one it replaces; of two replacing the same one, the first to reach the cloud counts.
  - [D-711](../decisions.md#phase-2-requirements-september-to-november-2026): An important undo warns what it will change and asks confirmation; a return to an earlier calibration is a new record.

### P164: BatchAssignment and Sequence (A111)

```mermaid
classDiagram
    BatchAssignment "coveringAssignments *" -- "coveredSequences *" Sequence
```

- Reading: A batch assignment covers the sequences its batch held when it was issued, less those a coordinator freed, moved out or withdrew afterwards (UC-06 V8.2). A sequence is covered by many assignments.
- Rule: For an assignment on an annotation batch, the sequences of the memberships of self.batch whose period includes self.issuedAt, whose sequence was not complete at self.issuedAt, and whose period is still open; empty for an assignment on a review batch.
- Kind: derived association.
- Decisions:
  - [D-903](../decisions.md#phase-2-requirements-september-to-november-2026): Only answers that reached the cloud before a hand-back count; later ones stay, not counted, and a coordinator may count them.

### P04: ObservationField and itself (A66)

```mermaid
classDiagram
    ObservationField "dependsOn *" -- "dependents *" ObservationField
```

- Reading: A field may depend on other fields, such as the sex on the species. A field has many fields that depend on it; a batch asking one asks what it depends on.
- Decisions:
  - [D-805](../decisions.md#phase-2-requirements-september-to-november-2026): A field may depend on any other field; a batch asks the fields it depends on where not Final; no circles.
  - [D-510](../decisions.md#phase-2-requirements-september-to-november-2026): A batch asking a field that depends on the species also asks the species where it is not Final.

### P11: Individual and Characteristic (A74)

```mermaid
classDiagram
    Individual "individuals *" -- "characteristics *" Characteristic
```

- Reading: An individual shows several characteristics of its species. A characteristic is shown by many individuals.
- Decisions:
  - [D-983](../decisions.md#phase-2-requirements-september-to-november-2026): Experts keep each species' list of characteristics for telling individuals apart, each change signed by its author.
  - [D-450](../decisions.md#phase-2-requirements-september-to-november-2026): Candidate individuals show those seen at the station first; each shows its characteristics; one individual per track per sequence.

### P15: Individual and Track (A79)

```mermaid
classDiagram
    Individual "individual 0..1" -- "sightings *" Track
```

- Reading: An individual has many sightings. A track is a sighting of one individual, or of none.
- Rule: The tracks whose individual field is Final with this individual (FieldOfASequence.finalIndividual)
- Kind: derived association.
- Decisions:
  - [D-450](../decisions.md#phase-2-requirements-september-to-november-2026): Candidate individuals show those seen at the station first; each shows its characteristics; one individual per track per sequence.
  - [D-286](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator proposes the individual and experts confirm it; the field becomes Final only after the species field.

### P18: Track and FieldOfASequence (A83)

```mermaid
classDiagram
    Track "track 0..1" -- "fields *" FieldOfASequence
```

- Reading: A track has many fields of a sequence, one per field answered per animal. A field of a sequence describes one track, or the whole sequence.
- Decisions:
  - [D-254](../decisions.md#phase-2-requirements-september-to-november-2026): The consensus rule applies to each observation field apart; each field of a sequence has its own state.
  - [D-749](../decisions.md#phase-2-requirements-september-to-november-2026): A flag names one field of one animal; she answers each doubtful field blind.
  - [D-288](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator labels tracks: each animal the detector finds and the tracker follows is one track in a sequence.

### P19: FieldOfASequence and FieldValue (A84)

```mermaid
classDiagram
    FieldOfASequence "finalFor *" -- "finalValues *" FieldValue
```

- Reading: A field Final holds the values the rule reached, several for the behaviour. A value is the final value of many fields of sequences.
- Rule: The values the consensus rule reaches over the current counted answers while state = Final
- Kind: derived association.
- Decisions:
  - [D-269](../decisions.md#consensus-and-review): Final belongs to one field of a sequence; a sequence is complete once every field its batch asks is Final.
  - [D-688](../decisions.md#phase-2-requirements-september-to-november-2026): A behaviour answered with several values votes value by value; a value added later gets no votes from earlier answers.
  - [D-293](../decisions.md#phase-2-requirements-september-to-november-2026): The species field becomes Final at the finest rank the answers support; an answer counts at its rank and above.

### P21: Assignment and Answer (A85)

```mermaid
classDiagram
    class Assignment {
        <<abstract>>
    }
    Assignment "assignment 0..1" -- "answers *" Answer
```

- Reading: An assignment holds many answers. An answer names the assignment it came through, or none when an expert corrects a Final field (UC-18).
- Decisions:
  - [D-544](../decisions.md#phase-2-requirements-september-to-november-2026): Replacing a person closes her assignment as Reassigned and issues a new one; each answer must name its assignment.
  - [D-903](../decisions.md#phase-2-requirements-september-to-november-2026): Only answers that reached the cloud before a hand-back count; later ones stay, not counted, and a coordinator may count them.
  - [D-967](../decisions.md#phase-2-requirements-september-to-november-2026): A coordinator may discard a Complete assignment's answers for some fields or all, with her reason.

### P23: Observation and FieldValue (A86)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    Observation "observations *" -- "values *" FieldValue
```

- Reading: An observation names one value, several for the behaviour, or none for a number field or not visible. A value is named by many observations.
- Decisions:
  - [D-688](../decisions.md#phase-2-requirements-september-to-november-2026): A behaviour answered with several values votes value by value; a value added later gets no votes from earlier answers.
  - [D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance.
  - [D-241](../decisions.md#phase-2-requirements-september-to-november-2026): An observation is one person's answer; her newer answer makes it Superseded; a flag is a mark, not a state.

### P24: Individual and Observation (A87)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    Individual "namedIndividual 0..1" -- "observations *" Observation
```

- Reading: An individual is named by many answers and proposals. An answer or a proposal on the individual field names one individual, or none when it is not identifiable.
- Decisions:
  - [D-286](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator proposes the individual and experts confirm it; the field becomes Final only after the species field.
  - [D-450](../decisions.md#phase-2-requirements-september-to-november-2026): Candidate individuals show those seen at the station first; each shows its characteristics; one individual per track per sequence.
  - [D-459](../decisions.md#phase-2-requirements-september-to-november-2026): The annotator answers field by field, animal by animal; each value records whether it accepted a proposal and from which model.

### P36: Message and itself (A100)

```mermaid
classDiagram
    Message "repliesTo 0..1" -- "replies *" Message
```

- Reading: A message may answer one earlier message. A message has many replies.
- Decisions:
  - [D-276](../decisions.md#phase-2-requirements-september-to-november-2026): Each message names the observation field it concerns; a reply concerns the field of the message it answers.

### P37: Answer and Message (A102)

```mermaid
classDiagram
    Answer "flaggedAnswer 0..1" -- "doubt 0..1" Message
```

- Reading: A flagged answer carries one doubt, the first message of the field's conversation. A message is the doubt of one flag, or of none.
- Decisions:
  - [D-271](../decisions.md#phase-2-requirements-september-to-november-2026): Each sequence has a conversation of dated, signed messages; a flag's or escalation's doubt is its first message.
  - [D-749](../decisions.md#phase-2-requirements-september-to-november-2026): A flag names one field of one animal; she answers each doubtful field blind.

### P40: SpeciesGroup and ReviewBatch (A110)

```mermaid
classDiagram
    SpeciesGroup "cutBy 0..1" -- "reviewBatches *" ReviewBatch
```

- Reading: A species group may be the cut of many review batches. A review batch cut by species group shows that group; one cut by survey has none.
- Decisions:
  - [D-507](../decisions.md#phase-2-requirements-september-to-november-2026): The reason of a doubt and its field are filters of a review partition; review batches are sized in doubtful fields.
  - [D-1114](../decisions.md#how-the-coding-runs): A review batch whose doubtful fields have no single species group shows no group.

### P48: SpeciesGroup and GroupReliability (A121)

```mermaid
classDiagram
    SpeciesGroup "speciesGroup 1" -- "reliabilities *" GroupReliability
```

- Reading: A species group has many reliabilities. A group reliability is for one species group.
- Decisions:
  - [D-715](../decisions.md#phase-2-requirements-september-to-november-2026): A species answer counts at its author's reliability for the species group; any other answer at her reliability for the field.
  - [D-723](../decisions.md#phase-2-requirements-september-to-november-2026): One reliability per person and field and one per person and species group; the two tables are kept apart.

### P49: ObservationField and FieldReliability (A122)

```mermaid
classDiagram
    ObservationField "field 1" -- "reliabilities *" FieldReliability
```

- Reading: A field has many reliabilities. A field reliability is for one field.
- Decisions:
  - [D-715](../decisions.md#phase-2-requirements-september-to-november-2026): A species answer counts at its author's reliability for the species group; any other answer at her reliability for the field.
  - [D-723](../decisions.md#phase-2-requirements-september-to-november-2026): One reliability per person and field and one per person and species group; the two tables are kept apart.

### P234: AnnotationBatch and BatchMembership (A231)

```mermaid
classDiagram
    AnnotationBatch "batch 1" -- "memberships *" BatchMembership
```

- Reading: An annotation batch has one membership for each stay of a sequence in it. A membership is of one annotation batch.
- Decisions:
  - [D-334](../decisions.md#phase-2-requirements-september-to-november-2026): Batch - Sequence (A6) is many-to-many, and the definitive conceptual model records it so.

### P235: Sequence and BatchMembership (A232)

```mermaid
classDiagram
    Sequence "sequence 1" -- "memberships *" BatchMembership
```

- Reading: A sequence has one membership for each stay in a batch. A membership holds one sequence.
- Decisions:
  - [D-334](../decisions.md#phase-2-requirements-september-to-november-2026): Batch - Sequence (A6) is many-to-many, and the definitive conceptual model records it so.

### P236: Freeing and BatchMembership (A233)

```mermaid
classDiagram
    Freeing "freeing 0..1" -- "freedMemberships 1..*" BatchMembership
```

- Reading: A freeing ends one or more memberships. A membership is ended by one freeing, or by none.

### P237: Escalation and GiveBack (A234)

```mermaid
classDiagram
    Escalation "escalation 1" -- "giveBacks *" GiveBack
```

- Reading: An escalation has one give-back for each field its specialist returned. A give-back returns a field of one escalation.

### P238: FieldOfASequence and GiveBack (A235)

```mermaid
classDiagram
    FieldOfASequence "field 1" -- "giveBacks *" GiveBack
```

- Reading: A field may be given back many times, once in each escalation. A give-back returns one field.

### P239: ConsensusRule and Audit (A236)

```mermaid
classDiagram
    ConsensusRule "ranUnder 1" -- "audits *" Audit
```

- Reading: A rule version has many audits. An audit runs under one rule version, whose audit line it reads.
- Decisions:
  - [D-739](../decisions.md#phase-2-requirements-september-to-november-2026): The audit sends a field to experts when MACE or the hierarchical model favours another value above 70%.

### P240: Audit and Calibration (A237)

```mermaid
classDiagram
    Audit "audit 0..1" -- "savedWith 0..1" Calibration
```

- Reading: An audit is saved with the calibration the coordinator accepted, or with none when she kept the values in use (UC-47 V3). A calibration carries the audit made with it, or none when it returns to earlier values (UC-47 V5.2).

### P241: ConsensusRule and NumberField (A238)

```mermaid
classDiagram
    ConsensusRule "ruleVersions *" -- "numberFields *" NumberField : NumberFieldSetting (association class)
```

- Reading: A rule version holds the range and the tolerance of each number field the organisation created; the count keeps its tolerance on the rule itself ([D-693](../decisions.md#phase-2-requirements-september-to-november-2026)). A field created after a version was signed adds its first setting to the version in force, signed by the person who creates the field (UC-43 Create step 1). A later change makes a new version (UC-37). A number field the organisation created takes its range and its tolerance from each rule version.
- Kind: association class NumberFieldSetting.
- Decisions:
  - [D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance.
  - [D-932](../decisions.md#phase-2-requirements-september-to-november-2026): A split keeps Final fields at the shared rank; kind and unit never change; range and tolerance are rule settings.
  - [D-693](../decisions.md#phase-2-requirements-september-to-november-2026): A count taken from tracks must match exactly; a count raised by hand agrees within a tenth of the median.

### P242: Calibration and Person (A239)

```mermaid
classDiagram
    Calibration "calibrations *" -- "weighedPeople *" Person : DrawingWeight (association class)
```

- Reading: A calibration learns the drawing weights of many people. A person has one drawing weight in each calibration.
- Kind: association class DrawingWeight.
- Decisions:
  - [D-709](../decisions.md#phase-2-requirements-september-to-november-2026): The calibration learns each person's box weight (1 / her average miss) and behaviour-span weight.

### P260: Observation over Answer, Proposal (G8)

```mermaid
classDiagram
    class Observation {
        <<abstract>>
    }
    Observation <|-- Answer
    Observation <|-- Proposal
```

- Kind: generalisation, complete and disjoint.
- Reason: Both classify one field of a sequence, with a time, values and boxes; only an answer has an author, an assignment and a count, and only a proposal has a model, a run and a probability. An answer never becomes a proposal. Attributes that stay empty together under invariants are low cohesion, and the structure replaces I-18, I-21, I-22 and I-46.
- Decisions:
  - [D-083](../decisions.md#phase-11-the-business-model-august-to-september-2026): Camtrap DP is adopted as the vocabulary, and the ubiquitous language is issued in English and Spanish.
  - [D-241](../decisions.md#phase-2-requirements-september-to-november-2026): An observation is one person's answer; her newer answer makes it Superseded; a flag is a mark, not a state.
  - [D-130](../decisions.md#phase-11-the-business-model-august-to-september-2026): Inference writes every proposal with its probability; the confidence threshold is a view setting that ships with the model.

### P261: ObservationField over NumberField (G9)

```mermaid
classDiagram
    ObservationField <|-- NumberField
```

- Kind: generalisation, incomplete and disjoint.
- Reason: A number field is permanently a number field ([D-932](../decisions.md#phase-2-requirements-september-to-november-2026)) and has properties no other field has, its unit and its range and tolerance in each rule version. Incomplete: most fields are plain observation fields.
- Decisions:
  - [D-803](../decisions.md#phase-2-requirements-september-to-november-2026): A field holds a list, one or several values per answer, or a number with unit, range and tolerance.
  - [D-932](../decisions.md#phase-2-requirements-september-to-november-2026): A split keeps Final fields at the shared rank; kind and unit never change; range and tolerance are rule settings.

### P262: Reliability over GroupReliability, FieldReliability (G10)

```mermaid
classDiagram
    class Reliability {
        <<abstract>>
    }
    Reliability <|-- GroupReliability
    Reliability <|-- FieldReliability
```

- Kind: generalisation, complete and disjoint.
- Reason: The two kinds are permanent and differ in one association, a species group against a field; [D-723](../decisions.md#phase-2-requirements-september-to-november-2026) keeps them as two tables.
- Decisions:
  - [D-723](../decisions.md#phase-2-requirements-september-to-november-2026): One reliability per person and field and one per person and species group; the two tables are kept apart.

## Pairs reviewed in another module

The following table lists the pairs that reach this module and appear on another page:

| Pair | Concepts | Reviewed in |
| --- | --- | --- |
| P166 | Organisation - ConsensusRule (A204) | [Synchronisation and membership](synchronisation-and-membership.md#p166-organisation-and-consensusrule-a204) |
| P173 | ObservationField - Model (A132) | [Models and datasets](models-and-datasets.md#p173-observationfield-and-model-a132) |
| P198 | TrainingRun - Track (A220) | [Models and datasets](models-and-datasets.md#p198-trainingrun-and-track-a220) |
| P177 | Acceptance - FieldValue (A135) | [Models and datasets](models-and-datasets.md#p177-acceptance-and-fieldvalue-a135) |
| P193 | CropPrediction - BoundingBox (A221) | [Models and datasets](models-and-datasets.md#p193-cropprediction-and-boundingbox-a221) |
| P197 | TrainingRun - ObservationField (A219) | [Models and datasets](models-and-datasets.md#p197-trainingrun-and-observationfield-a219) |
| P212 | DatasetVersion - ObservationField (A171) | [Models and datasets](models-and-datasets.md#p212-datasetversion-and-observationfield-a171) |
| P208 | DatasetVersion - Answer (A23) | [Models and datasets](models-and-datasets.md#p208-datasetversion-and-answer-a23) |
| P246 | PredictedCategory - FieldValue (A243) | [Models and datasets](models-and-datasets.md#p246-predictedcategory-and-fieldvalue-a243) |
| P251 | Epoch - ObservationField (A248) | [Models and datasets](models-and-datasets.md#p251-epoch-and-observationfield-a248) |
| P252 | Epoch - FieldValue (A249) | [Models and datasets](models-and-datasets.md#p252-epoch-and-fieldvalue-a249) |
| P254 | DatasetVersion - FieldValue (A251) | [Models and datasets](models-and-datasets.md#p254-datasetversion-and-fieldvalue-a251) |
