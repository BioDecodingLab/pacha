# Glossary

<!-- markdownlint-disable MD013 -- each table row holds one term and cannot wrap -->

## Overview

This page defines every term of PACHA's ubiquitous language, grouped by the module that owns it, and gives the Spanish word the screens show. The page condenses the dictionary of the registers (version 237, with the decisions of 11 November 2026) and its builder input. The model and the code use the English term, with Camtrap DP's names wherever the standard has one, and each person chooses Spanish or English on screen ([D-105](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-466](decisions.md#phase-2-requirements-september-to-november-2026): the Spanish follows the standard's official translation). PACHA therefore publishes its data without a vocabulary migration. A missing word enters the dictionary before any other text uses it ([D-110](decisions.md#phase-11-the-business-model-august-to-september-2026) to [D-113](decisions.md#phase-11-the-business-model-august-to-september-2026)).

Each term sits with the module whose concept list in the bounded-context map names it. A term that names no concept sits with the module whose operations compute or serve it. Where an original and a later decision disagree, the later decision governs and the row cites it, as for control photo ([D-1086](decisions.md#design-points-fixed-before-the-code)), the state Queued ([D-1090](decisions.md#the-model-and-how-it-is-reviewed)) and the version record ([D-1097](decisions.md#design-points-fixed-before-the-code)). Examples are invented. States appear as one row per object, with every Spanish state word in the row. A last table lists the retired words.

## Background

The following table defines each technical term this page relies on:

| Term | Definition | Example |
|---|---|---|
| ubiquitous language | The one set of words that the people and the software of a bounded context share, with one term per concept and one meaning per term (Learning Domain-Driven Design, Ch. 2). | The dictionary says "media" for every photo or video file and retires "image", which left out the videos. |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). PACHA builds each of its seven as one package of one application, and a checker refuses imports across packages ([D-1039](decisions.md#technology-of-the-modules)). | Annotation, BC1, is one bounded context and one module. |
| Camtrap DP | The Camera Trap Data Package, the standard of TDWG (Biodiversity Information Standards) for exchanging camera-trap data, which PACHA's export writes ([D-083](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](decisions.md#phase-11-the-business-model-august-to-september-2026)). | A deployment keeps the standard's names cameraHeight and cameraTilt. |
| GBIF | The Global Biodiversity Information Facility, the international network that publishes biodiversity data in standard formats such as Camtrap DP. | A package meant for publication needs a data licence that GBIF accepts. |
| open-host service | A relation in which a context publishes its data in a public format that consumers read without knowing its own model (Learning Domain-Driven Design, Ch. 4). | Publication and analysis exports Camtrap DP packages that GBIF reads. |
| state machine | A drawing of the states an object passes through and the events that move it from one state to another. | A camera moves from Registered to Deployed when its deployment is saved. |

## BC1 Annotation

Annotation turns the media of a season into Final observation fields. The following table gives its terms:

| Term | Spanish screen word | Definition | Example |
|---|---|---|---|
| observation | Observación | One classification of one field of a sequence: a person's answer or a model's proposal. Only the export turns the values derived from all answers into Camtrap DP observations ([D-1054](decisions.md#the-model-and-how-it-is-reviewed): the word keeps one meaning in PACHA). | An annotator records "tapir" for a sequence. |
| observation field | campo de observación | Something an observation records about an animal, such as species, sex or behaviour, with the values it may take. Each organisation defines its fields without code, and the consensus rule judges each field on its own. A category is a value a model predicts, never a field. | The organisation adds the field "Tail length". |
| number field | campo numérico | An observation field answered with a number. | "Tail length" in centimetres. |
| number field setting | ajuste del campo numérico | The range and the tolerance one rule version gives one number field. | 0 to 120 cm, 2 cm. |
| field value | valor del campo | One value a list field may take. | "Male" for the sex. |
| field dependency | Depende de | The fields an observation field needs: a batch that asks the field also asks them where they are not Final. A circle of dependencies is refused. | The sex field depends on the species field. |
| translation | traducción | The optional second name of a field or a value, one per language PACHA offers. A missing translation shows the original. | The field "Sex" shows "Sexo" on a Spanish screen. |
| level of measurement | nivel de medición | The kind of scale a field's values lie on, which sets the field's agreement alpha: nominal, ordinal or ratio. | Life stage is ordinal: young before juvenile before adult. |
| observationLevel | Nivel de la observación | Whether a classification applies to one file or to a whole event. PACHA records observations at event level, the sequence, and an export adds one row of media level for each box. | A bounding box is at media level. |
| observationType | Tipo de observación | What kind of thing was recorded: animal, human, vehicle, blank, unknown or unclassified. | A roadside photo of a lorry is "vehicle". |
| classificationMethod | Método de clasificación | Whether a person or a model made the latest classification: human or machine. | "machine" for a detector's proposal. |
| classifiedBy | Clasificado por | The person or algorithm that classified. | A detector version. |
| classificationProbability | Probabilidad de la clasificación | Certainty of the latest classification, from 0 to 1. | 0.45. |
| classificationTimestamp | Fecha y hora de clasificación | When that classification was made. | The time of an answer. |
| scientificName | Nombre científico | The scientific name recorded. A coarser rank is a name higher in the taxonomy. | "Tapirus" instead of a full species name. |
| count | Número de individuos | Number of individuals observed. | Two animals in a sequence. |
| count (of a species) | número de individuos | The animals of one species in an answer, likewise people or vehicles. PACHA takes it from the tracks, and the annotator may raise it for a group too large to box. | A flock of 40 birds raises the count above its 3 tracks. |
| lifeStage / sex / behavior | Etapa de desarrollo / Sexo / Comportamiento | Optional attributes of an animal observation. A behaviour may hold several values in one answer, and each becomes Final on its own. | Behaviour "Come" and "Vigila" in one answer. |
| life stage | etapa de vida | The age class of an animal: adult, juvenile, young or unknown. The export writes Camtrap DP's adult, subadult and juvenile. | "Cría" on a screen. |
| individualID | ID del individuo | Identifier of one recognised animal, possible only for species with unique natural markings. The individualID stays optional. | A spotted cat has an ID, a tapir has none. |
| species | especie | A value of the species field: one taxon of the organisation's species list, with its rank and threat categories. | Tapirus pinchaque. |
| species group | grupo de especies | A group of species that the consensus rule treats together, with an accepted rank in each rule version. | Small rodents. |
| taxonomic group | grupo taxonómico | A class, order or family of the species list, from which experts and specialists take their specialties. | Felidae. |
| threat category proposal | propuesta de categoría de amenaza | A threat category proposed for one species, which a coordinator accepts or rejects. | A proposal of "Endangered". |
| sensitive species | especie sensible; como motivo de revisión, Especie sensible | A species whose stations everyone but coordinators sees at about 11 km, by default one listed vulnerable or worse. Its species field takes the strict vote: two experts, or one expert and two annotators, among those who agree. | The mountain tapir, Endangered. |
| species consensus setting | ajuste de consenso de la especie | The threat categories and the sensitive mark one rule version gives one species. | Endangered on both lists. |
| group consensus setting | ajuste de consenso del grupo | The accepted rank one rule version gives one species group. | Genus for small rodents. |
| bounding box | caja delimitadora | An axis-aligned rectangle that locates one animal, person or vehicle on one medium, relative to its width and height. | A box around a bear on one photo. |
| bboxX, bboxY, bboxWidth, bboxHeight | Coordenadas del Bbox | The four coordinates of a box. An observation's box takes the weighted median of each side of the boxes people drew. | Four numbers from 0 to 1. |
| track | pista | One animal, person or vehicle in a sequence: its boxes across photos and clip frames, found by the detector and linked by the tracker, or drawn by the annotator. A track may have gaps, and two tapirs are two tracks. | One track per bird in a flock of three. |
| behaviour span | tramo de comportamiento | A stretch of one track marked with a behaviour. Spans of one behaviour that overlap by half or more become one span, from the weighted median of their starts to that of their ends. | "Camina" from frame 4 to frame 19. |
| kind of a box | clase de caja | How a box was made: proposed by the detector, placed by a person or filled by PACHA. | A box the annotator moved is "placed by a person". |
| suggestion | sugerencia | The box PACHA shows on a frame where the selected animal has none: its last box, carried along and not saved. | A grey box on frame 6. |
| placed box | caja colocada | A box a person drew, moved or confirmed. PACHA never changes one by itself. | The annotator drags a box on frame 5. |
| confirm a box | confirmar caja | To accept a suggestion or a filled box as it stands. The confirmed box becomes a placed box. | One click on a suggested box. |
| fill | rellenar | What PACHA does between two boxes of one animal, and after the last box. The fill shows a smooth curve at once, then replaces it with boxes that follow the animal in the images. | Frames 6 to 9 between two placed boxes. |
| stretch | tramo | The part of a track between two frames that a person marks, to fill again, to delete or to give to another animal. | Frames 10 to 14. |
| gap (in a track) | hueco | Frames of a track with no box, because the animal hid or left and came back. PACHA never fills a gap by itself. | An animal behind a tree for 5 frames. |
| no longer seen | ya no se ve | The annotator's statement that an animal has left from one frame on. The animal's boxes end at the next gap or at the end of the track. | A deer leaves the frame at frame 12. |
| field of a sequence | campo de una secuencia | One observation field of one sequence, for one track when the field is answered per animal. | The species of sequence ST03_R1-0437, track 1. |
| shown field | campo mostrado | A field whose answers a coordinator showed on purpose, with the moment she did. | A coordinator who also holds the expert role shows a field after a warning. |
| not public mark | marca «no público»; en pantalla, no público | The mark on one medium that holds a person or a vehicle: it keeps the file out of every publication package until a coordinator's signed act lifts it ([D-1041](decisions.md#technology-of-the-modules): Annotation owns the mark and writes it in the same act as the answer). At export it becomes filePublic = false. | A photo of a ranger carries the mark. |
| filePublic | Archivo multimedia público | False when a file must not be published. The standard names the protection of people's privacy as the reason. | A photo of a person has filePublic false. |
| answer | respuesta | What one person records for one field of a sequence: a value, not visible or unknown, with an optional comment. The answer counts in the consensus rule and stays hidden from other voters until the field is Final. | "Female" for the sex of one track. |
| disposition | disposición | What a person does to the proposals on a field: confirm, correct or override them. Her disposition is her answer. | The annotator confirms a proposed species. |
| proposal | propuesta | An observation made by a model that no person has disposed of yet. | A classifier proposes "tapir" at 0.95. |
| accept a proposal | aceptar la propuesta | To take a model's proposal as one's own answer. Only through acceptance does a model's guess count in the vote ([D-938](decisions.md#phase-2-requirements-september-to-november-2026): programs have no vote). | One action accepts every value on which two models agree. |
| override | sobrescribir | To reject a proposal outright: the model saw something that is not there. | A box around a rock is overridden. |
| flag for review | marcar para revisión | To mark a field one cannot answer or doubts, so that experts answer it; the flag carries a doubt. An annotator's flagged field is recorded as unknown, which is not a vote. | The annotator flags a blurred night photo. |
| doubt | duda | The text a flag carries: the person's own words, or the ready text "I don't know". The doubt opens the field's conversation. | "Maybe a male". |
| unknown (answer) | desconocido | The answer of a person who cannot tell what the sequence shows. An annotator's unknown is not a vote and sends the field to experts; an expert's unknown is a vote. | Two experts agree that nobody can name the animal. |
| not visible | No se ve | An answer meaning the media do not show what a field asks. A not-visible answer counts like any value and can become Final. | The sex at night. |
| set aside (a sequence) | dejar para luego | To leave a sequence to answer later. PACHA keeps the annotator's boxes and answers on her computer and returns the sequence at the end of her batch. | A sequence with a hard track waits until the end. |
| image analysis kit | kit de análisis de imagen | The tools an annotator uses to see better, such as magnifier, contrast and brightness, and difference between stills. A tool changes only what she sees. | The contrast control evens out a night photo. |
| comment | comentario | A short note a person attaches to her own answer. The comment stays hidden like the answer until the field is Final and is exported as the observation's comment. | "Only the tail is visible". |
| conversation | conversación | The dated messages about one sequence, written by experts, specialists and coordinators, each naming its field. An expert reads those of a field only after she answers it. | An expert replies to a doubt. |
| message | mensaje | One dated, signed message about one field of a sequence. | The doubt that opens a flag. |
| message erasure | borrado de un mensaje | A coordinator's erasure of one message's text, with her reason. «mensaje eliminado» keeps its place. | A phone number typed in a message. |
| blind answering | respuesta a ciegas | Nobody who votes sees other people's answers on a field before it is Final, so each answer stays independent. | An expert sees earlier answers only after she answers. |
| consistency rules | reglas de coherencia | The checks every answer passes before it is saved. An error blocks the save, and a warning asks for a second look. | An individual without a species is an error. |
| become Final | quedar Final | What happens to a field when the consensus rule is met for it. A sequence never becomes Final: it becomes complete. | Three agreeing answers make the species Final. |
| final record | registro final | A field of a sequence that is Final. The final record returns to Open when an expert's answer, a change of the rule, a calibration or a person's own new answer breaks the rule. | An expert disagrees with a Final species. |
| unresolved | sin resolver | Not a state: a field that is Open with answers that still disagree after experts answered it. | Two experts name different species. |
| needs another expert or a specialist | necesita otro experto o un especialista | The coordinators' list of fields that wait because the expert they need does not exist ([D-941](decisions.md#phase-2-requirements-september-to-november-2026)). | The only active expert flags a field. |
| batch | lote | A set of whole sequences, or in a review batch of doubtful fields, prepared for distribution; never a training mini-batch. A batch has no name: its readable code identifies it. | A coordinator cuts a batch by card. |
| annotation batch | lote de anotación | A batch of whole sequences, each asked the fields the coordinator chose. Only one open annotation batch holds a sequence at a time. | 120 sequences asked for species and count. |
| batch membership | pertenencia al lote | One stay of one sequence in one annotation batch, with its rank and its period. | Sequence 0437 in batch S26-1002-7f3a. |
| open batch | lote abierto | A batch from the moment its partition is accepted until it is complete, cancelled or deleted. The open batch holds each sequence until that sequence is complete or the coordinator frees it. | A batch with no assignment yet is open. |
| free (a sequence) | liberar (una secuencia) | To make an open annotation batch stop holding a sequence, so that it can enter a new partition. PACHA frees a sequence when it is complete. | Cancelling a batch frees its sequences. |
| freeing | liberación | A coordinator's act that takes sequences out of an annotation batch while it goes on, with her reason. | Removing 5 unanswered sequences. |
| batch priority | prioridad del lote | The best rank among the sequences of a batch cut from a released prioritised set, rank 1 being highest. Nobody sets it by hand. | A batch holding rank 1 and rank 9 has priority 1. |
| confidence threshold | umbral de confianza | The line on classificationProbability above which a machine observation shows as a proposal. A view setting, never applied at inference ([D-130](decisions.md#phase-11-the-business-model-august-to-september-2026): the model writes every proposal with its probability). | A slider at 0.5. |
| confidence band | banda de confianza: segura, insegura, muy insegura, sin propuesta | One of four groups by the model's confidence: sure (0.80 or more), unsure (0.50 to below 0.80), very unsure (below 0.50) and without a proposal. A coordinator filters by band, and a band changes no stored value. | A sequence at 0.45 is very unsure. |
| partition lock | bloqueo de partición; en pantalla, reserva | A coordinator's exclusive right, while she partitions, over the level she asked for; two requests collide when their levels share sequences. The lock lapses 10 minutes after her computer stops answering ([D-904](decisions.md#phase-2-requirements-september-to-november-2026): it counts from her computer's last answer, not her last click). | A station and one of its deployments collide. |
| batch difficulty | dificultad del lote | An estimate shown with every batch, easy, medium or hard, with reasons: night and clip shares, model uncertainty, animals per sequence and model disagreement. The batch difficulty never runs a model. | A night batch of clips reads "hard". |
| night batch, day batch | lote de noche, lote de día | A batch is a night batch when more than half of its media were taken at night, and a day batch otherwise. Neither kind is stored. | 60% night media makes a night batch. |
| recommended batch | lote recomendado | The one batch PACHA marks for a person among those on offer: highest priority, then the kind she answers best, then the shortest. | A badge on one batch in the offer. |
| readable code | código legible | The short code people see for a batch: survey code, creation date and the last four characters of its identifier. | S26-1002-7f3a. |
| blind batch | lote ciego | A batch whose annotators see no boxes, tracks or species proposals and draw their own, so that agreement on boxes measures people alone. The blind batch is blind only when the coordinator marks it so. | A small blind batch each season. |
| review batch | lote de revisión | A batch of doubtful fields made from the review queue. The review batch stays on the experts' offer until it has as many people as its most demanding field needs. | A batch of flagged species fields. |
| held field | campo del lote de revisión | One doubtful field as one review batch holds it, with the period it held it. | A flagged field held for 3 days. |
| review queue | cola de revisión | The pool of doubtful fields: flagged, disputed, drawn for the random check or the audit, and others. Nobody reviews from it directly: a coordinator makes review batches from it. | A Final field drawn for the random check waits here. |
| review queue entry | entrada de la cola de revisión | One doubtful field waiting in the review queue, with the reason that sent it. | «Comprobación al azar». |
| random check | comprobación al azar | A sequence PACHA draws whole among those with Final fields, 10% by default, for an expert to answer blind. Every computer draws the same sequences from the sequence identifier, the arrival stamp of the record that made its last field Final and the rule version in force then ([D-1085](decisions.md#design-points-fixed-before-the-code): so PACHA keeps no record of the draw; [D-1095](decisions.md#design-points-fixed-before-the-code): a new rule version leaves earlier draws unchanged). | One in ten sequences with Final fields is drawn. |
| blank sweep | barrido de blancos | An expert's pass over the blanks that someone disputed and over a random audit sample of the others, 10% by default, each blank answered on its own. Every computer draws the same sample ([D-1085](decisions.md#design-points-fixed-before-the-code)). | A blank disputed by an animal answer goes to the sweep. |
| filtered set | conjunto filtrado | The subset of a batch matching one filter. | Only the sequences with a tapir. |
| prioritised set | conjunto priorizado | The unannotated sequences ranked by how much the model would learn from a human answer. The prioritised set is the input of partitioning, which cuts it in rank order. | Rank 1 is the sequence the model is least sure of. |
| active learning | aprendizaje activo | A way of choosing which items people label next by how much the model would learn from their answers, so that the model improves with less human work. | Sequences the model is unsure of, such as a tigrillo at 0.45, go out first. |
| overlap | solapamiento | The same batch assigned to several people, the normal case, since the consensus rule needs several answers per field. PACHA refuses a person only when every sequence she has not answered already has the people its rule needs. | Three annotators on one batch. |
| batch overlap | solapamiento de lotes | Doubtful fields shared by two review batches. Batches no longer overlap, except the review batches of the experts' check, which hold the same sequences, one per expert ([D-726](decisions.md#phase-2-requirements-september-to-november-2026)). | Each of three experts gets a review batch of the same sequences. |
| open load | carga abierta | The assignments a person holds that are not Complete. | An annotator holds 2 open assignments. |
| assignment | asignación | A piece of work given to one person: a batch to work, or the fields an expert escalates to another expert or a specialist. An assignment is the thing that closes. | An annotator receives a batch. |
| batch assignment | asignación del lote | An assignment of one batch to one person. | A coordinator assigns batch S26-0918-3a6e to an annotator. |
| review assignment | asignación de revisión | An assignment of a review batch to an expert or a specialist, or of one escalated field to a named expert. Experts review only in review batches. | A coordinator names an expert on a review batch. |
| blank-sweep assignment | asignación de barrido de blancos | No longer a separate kind: the blank sweep runs inside review batches, one blank at a time. | A review batch holds the disputed blanks. |
| hand back | devolver | To return an assignment unfinished, with one of six reasons; answers already in the cloud store stay and count. The batch goes back on offer. | An annotator returns a batch for lack of time. |
| hand-back | devolución | A person's return of an assignment, or PACHA's return of a specialist's assignment when her time runs out. | A specialist's time limit passes. |
| give-back | devolución de un campo | A specialist's return of one escalated field, with her reason. | A specialist cannot choose between two individuals. |
| escalate | escalar | To hand a sequence an expert cannot decide to another expert or a specialist. Only experts escalate; annotators flag. | An expert names a specialist for a hard field. |
| escalation | escalamiento | Fields of a sequence an expert hands on, with her doubt as a message in each field's conversation. | Two fields escalated together. |
| assignment closing | cierre de la asignación | How an assignment ended before its work was done: handed back, reassigned or cancelled. | A hand-back closes it as Handed back. |
| reassignment | reasignación | A coordinator's replacement of one person on an assignment. The reassignment closes the assignment and issues a new one. | A second annotator replaces the first. |
| cancellation of an assignment | cancelación de una asignación | A coordinator's cancellation of one assignment, alone or with its batch, with her reason. | A cancelled batch with its assignments. |
| discarded answer | respuesta descartada | An answer a coordinator stops counting, with her reason. It stays in the history, marked not counted, and discarded never means deleted. | Counts from a misused tool are discarded. |
| discard | descarte | A coordinator's act that stops a group of answers from counting, with her reason. | Discarding 140 answers of one batch. |
| consensus rule | regla de consenso | The rule that turns the current answers on one field into its state: a reliability-weighted vote with sequential stopping. A field becomes Final when its leading option is far enough ahead and at least three people agree, an expert counting as two ([D-990](decisions.md#phase-2-requirements-september-to-november-2026)); only people vote ([D-938](decisions.md#phase-2-requirements-september-to-november-2026): programs have no vote). | Three annotators agree on a species. |
| rule version | versión de la regla | One version of the organisation's consensus rule: every parameter as one coordinator signed them. | Version 8 raised the minimum of agreeing people from 3 to 4. |
| retirement threshold | umbral de retiro | How much agreement ends the work on a field: a value of the consensus rule, one for the whole organisation. | The agreement target of the rule. |
| settled rank | rango acordado | The finest rank at which answers on a species field meet the rule. An answer counts at its own rank and every rank above it. | Only the genus is agreed. |
| accepted rank | rango aceptado | The rank a coordinator accepts as enough for a species group. | Species for the tapir, genus for small rodents. |
| reliability | confiabilidad | The probability that a person's answer is right: 0.80 for an annotator and 0.97 for an expert or specialist until a calibration learns each person's value. The rule turns it into points, ln(r/(1-r)), which gives 1.39 and 3.48. | Two experts and one annotator overturn three annotators. |
| calibration | calibración | The signed record that sets each person's reliability per species group and field, and each model's precision per category, learned from fields an expert confirmed, among them a random 10% of Final sequences. A coordinator accepts it, and the rule judges every field again with its numbers. | A calibration reopens fields that stop being Final. |
| role average | promedio del rol | One role's average reliability in a calibration, toward which each person's learned value is pulled. | The annotator average. |
| group reliability | fiabilidad por grupo | The probability that one person's species answer is right, for one species group, as one calibration learned it. | 0.91 for felids. |
| field reliability | fiabilidad por campo | The probability that one person's answer to one non-species field is right. | 0.85 for the sex field. |
| drawing weight | peso del dibujo | One person's box weight and span weight in a calibration, which weigh her boxes and spans in the weighted medians. | A careful annotator weighs more. |
| model precision | precisión del modelo | One model's precision for one category, as one calibration learned it. | 0.93 for tapir. |
| audit of the rule | auditoría de la regla | The check, in each calibration, of every Final field by two statistical models, MACE and hierarchical Dawid-Skene. A field goes to experts when either is surer of another value than the audit line, 70% by default, and the audit never changes a field itself. | A Final field goes to the experts. |
| audit disagreement | desacuerdo de la auditoría | A field on which one audit model is surer of another value than the rule. The audit disagreement goes to the experts. | A field flagged by MACE. |
| weighted median | mediana ponderada | The middle value once each value counts by its weight: sort, add the weights in order, take the value where the total passes half. | A far-off box moves the result little. |
| field consensus setting | ajuste de consenso del campo | The agreeing answers one rule version asks of one restricted field. | One answer for a restricted field. |
| restricted field | campo restringido | A field whose values a coordinator marked restricted: coordinators choose whether experts and specialists may also see and answer it, and everyone else sees it hidden. A restricted field never enters a dataset version saved after the mark. | A deployment note column. |
| Krippendorff's alpha | alfa de Krippendorff | The statistic for how much people agree on a field, corrected for chance, from 0 (chance) to 1 (perfect). The lower end of its 95% interval gives the mark: 0.800 or more is reliable, 0.667 or more tentative. | 0.82 on the species field. |
| overlap (IoU) | superposición (IoU) | How much two boxes around one animal coincide: shared area divided by total area, from 0 to 1. Boxes at 0.5 or more count as the same box. | Two boxes at 0.67 match. |
| keep-or-fix alpha | alfa de conservar o corregir | Outside blind batches, the agreement on whether two people made the same choice with a detector box: both kept it or both changed it. | Both annotators resize one box. |
| individual | individuo | One animal recognised by its natural marks, recorded in the catalogue with a code and a reference photo of each flank. Not identifiable is a valid answer. | A bear identified by its chest mark. |
| catalogue of individuals | catálogo de individuos | The experts' list of known individuals by species: code, marks, reference photos and sightings. | The catalogue of one bear species. |
| characteristic (of an individual) | característica (de un individuo) | A mark or trait that helps tell one individual apart. Experts keep each species' list, each change signed. | A torn ear edge. |
| ghost (individual) | fantasma | One real individual given two identities, so it counts twice. Ghosts make capture-recapture overestimate abundance. | One bear recorded as two codes. |
| merge | fusión | The joining of two individual records found to be one animal. Undoing it restores both codes and keeps the merge in the history. | Codes 12 and 31 become one animal. |
| reference photo | foto de referencia | A photo of one flank of an individual, kept in the catalogue to recognise it. | The left flank of a bear. |
| States of field of a sequence | Sin anotar, Abierta, Final | Unannotated: nobody answered; Open: answers exist and the rule is not met, or a flag waits for an expert while the organisation has one; Final: the rule is met. Only a field is Final, and the sequence is complete. | A species field moves from Sin anotar to Final. |
| complete (sequence) | completa | A sequence is complete when every field its batch asks is Final, answered not visible or closed by an expert as not decidable. | One slow field keeps its sequence from being complete. |
| States of answer | Vigente, Reemplazada | Current: a person's latest answer, which counts. Superseded: replaced by her own newer answer and kept in the history. | A corrected answer becomes Reemplazada. |
| States of assignment | Emitida, En curso, Completada, Devuelta, Reasignada, Cancelada | Issued: given, not opened; Being worked: opened; Complete: nothing is left for her. Handed back, Reassigned and Cancelled close it early. | Emitida to En curso when the annotator opens the batch. |
| States of batch | Abierto, Completo, Cancelado, Eliminado | Open leads to Complete when its last sequence or field is complete, to Cancelled when a coordinator cancels it with a reason, or to Deleted when nothing points at it or a split or merge ends it. | A finished batch is Completo. |
| States of individual | Propuesto, Confirmado, Fusionado, Eliminado | Proposed becomes Confirmed when the individual field is Final. Confirmed becomes Merged by a merge, which an undo reverses, or Deleted. | A merged code is Fusionado. |
| States of threat category proposal | Pendiente, Aceptada, Rechazada | Pending becomes Accepted or Rejected by a coordinator's decision. | A proposal accepted into a new rule version. |

## BC2 Synchronisation and membership

Synchronisation and membership lets every member's computer write the organisation's one store in its own cloud folders, with no server. The module also holds people, roles, keys, signatures and trusted time. The following table gives its terms:

| Term | Spanish screen word | Definition | Example |
|---|---|---|---|
| organisation | organización | A group that runs camera traps with PACHA, with its own members, store, consensus rule and data, kept apart from every other organisation. | A reserve trust and its rangers. |
| default licences | licencias por defecto | The two licences every export starts with, set once by the organisation: one for data and one for media. A package for publication needs a data licence GBIF accepts: CC0, CC BY 4.0 or CC BY-NC 4.0. | Data under CC BY 4.0, media under CC BY-NC 4.0. |
| organisation switch | selector de organización | The control at the top of PACHA that names the organisation a person works in. Each organisation stays apart on her computer ([D-776](decisions.md#phase-2-requirements-september-to-november-2026)). | A person who belongs to two organisations picks one. |
| role grant | concesión de rol | One role given to one person for a span of time. | The specialist role until 31 December. |
| person | persona | A member of the organisation in any role; a volunteer is a person who annotates, not a role ([D-397](decisions.md#phase-2-requirements-september-to-november-2026)). She is retired by status and never deleted while work points at her. | An annotator with a display name. |
| person file | archivo de persona | The file that holds what PACHA knows of a person. The shared folder holds her names, and the coordinators' folder holds her contact. | A contact file only coordinators open. |
| display name | nombre visible | The name others see in conversations and assignments. The display name is unique inside one organisation and carries no username. | "Annotator 7" |
| annotator | anotador | A volunteer or biologist who classifies sequences. A role of a person, not a concept of its own. | A student volunteer. |
| coordinator | coordinador | Whoever prepares batches and distributes assignments. | The person who cuts a batch by card. |
| expert | experto | The biologist, whose answer counts in the consensus rule at 0.97 at the start. She reviews in review batches and accepts or rejects models. | A biologist who answers escalated fields. |
| specialist | especialista | A person invited for hard cases only, with an end date. She works on fields an expert escalates to her by name, and her answer counts as an expert's. | A mammal specialist invited for one season. |
| ML practitioner | especialista en aprendizaje automático | The machine-learning (ML) role that configures and runs training and inference, produces metrics, generates dataset versions and triggers retraining. | A researcher who runs a training run. |
| invited person | persona invitada | Someone the organisation shared its cloud store with. She becomes a person by signing up. | A new volunteer with a shared folder. |
| sign up | registrarse | What an invited person does once in each organisation she joins: pastes its join code, signs in with her storage account and gives her display name. PACHA then creates her computer's key. | A volunteer joins and accepts the commitment. |
| confidentiality commitment | compromiso de confidencialidad | The commitment each member accepts at sign-up to keep confidential the people she sees in photos and videos. Declining withdraws her sign-up. | A paragraph the organisation writes. |
| founder | fundador | The person who founds the organisation in PACHA. She becomes its first coordinator, and every later sign-up checks her signature on the founding record. | A director who creates the organisation's folder. |
| founding record | registro fundacional | The first record of an organisation's store, signed by its founder: the organisation's name and first coordinator. The founding record never changes. | Shown to a person before she joins. |
| client record | registro del cliente | A signed record by which a coordinator replaces the client of the founding record. | Replaces a full Google client. |
| join code | código de unión | The short text a coordinator sends an invited person. The join code carries the organisation's storage client and the fingerprint of its founding record. | Pasted at the first sign-in. |
| storage client | cliente del almacenamiento | The registration in the storage's console through which PACHA reaches people's storage. Each organisation registers its own. | A Google client that admits 100 people. |
| inactive (person) | inactiva | The status of a person who has left. PACHA withdraws her folders and deletes the organisation's local copy from her computer. | A volunteer who left the project. |
| anonymise | anonimizar | To erase a person's name and contact while keeping her work under an anonymised record. Anonymising cannot be undone. | An annotator asks to leave. |
| identifier | identificador | The internal code every record carries, a UUID version 7, the standard unique identifier that starts with its creation time, made on the computer that creates the record. Records from different computers never collide and sort by creation time. | A batch is linked by identifier and read by its readable code. |
| record | registro | One fact a person creates, such as an answer, a flag or a deployment. The record never changes once written: a change is a newer record that supersedes it. | An answer to a species field. |
| record file | archivo de registros | The file in which one computer sends its new records, at most one every fifteen minutes unless an act is urgent. The record file is signed, stamped twice, uploaded once and never changed. | One file per folder per send. |
| bundle | paquete semanal | One week's record files of one folder, packed unchanged into one ZIP by the first coordinator's computer to synchronise each Monday. A new computer receives a season as bundles. | The files of one week. |
| signature | firma | The proof of authorship a record file carries, made with its author's private key. A file that fails the check is rejected and reported. | A computer signs a file. |
| seal (of a record) | sello del registro | The fingerprint each record gets of its own: the SHA-256 hash, a standard one-way digest, of its line as written ([D-1092](decisions.md#design-points-fixed-before-the-code): programs hash the bytes they read and never rewrite the record). A coordinator can blank one record while the file still checks. | The fingerprint of one answer. |
| blank (a record) | vaciar (un registro) | A coordinator's signed act, with her reason, that removes a record's body and keeps its fingerprint and other envelope fields. | An erased message text. |
| computer key | clave del computador | The signing key of one of a person's computers, kept in the operating system's secure store, one per organisation. A coordinator revokes it when the computer is lost. | A laptop key revoked after a theft. |
| countersignature (of a key registration) | refrendo (del registro de una clave) | The signed record by which the first coordinator's computer to receive a new key's registration stamps it. Every computer trusts the key by it ([D-954](decisions.md#records-and-trust): the storage's record of who wrote a registration is not trusted). | A new laptop key waits for it. |
| connected devices | Dispositivos conectados | A person's computers with PACHA, each with its own key. She disconnects one she lost, which revokes its key, but never the one she uses. | Two laptops in "Tu registro". |
| disk lock | cifrado del disco | The operating system's encryption of a computer's disk, BitLocker or FileVault. PACHA checks at sign-up and every start that it is on and warns if not. | A Windows laptop without device encryption gets a warning. |
| arrival check | control de llegada | The check every computer makes on each record that reaches the cloud store, against the state at its arrival time. A record that fails stays in the history, marked not counted, and its author is told. | A record from a revoked key is refused. |
| checked time | hora verificada | The time PACHA writes on an action: the last real time from the cloud store, cross-checked by three time servers, plus its stopwatch, in Coordinated Universal Time (UTC). The checked time never comes from the computer's clock alone. | The time on an answer. |
| estimated time | hora estimada | The time written after a restart without a connection: the computer's clock plus its last known error. The estimated time serves the history only. | An answer made offline. |
| stopwatch | cronómetro | The counter inside PACHA that the user cannot change. The stopwatch measures the time since PACHA last obtained the real time. | Adds 12 minutes to the last real time. |
| notary stamp | sello de tiempo | A signed receipt from a time-stamp authority (RFC 3161) that a record file's fingerprint existed at a given time. Each file gets two stamps from different authorities, and the later one is its arrival time. | A file stamped by two authorities. |
| witness record | constancia de recepción | A signed record by which a coordinator's computer certifies when PACHA received a file marked stamp pending, while no notary answers. | An outage writes one per pending file. |
| outbox | bandeja de salida | Where a person's answers, flags and messages wait, in order, when the connection drops; they go out in one send when it returns. On screen it reads «por enviar». | Ten answers wait during a short outage. |
| access check | control de acceso | The comparison PACHA makes at every synchronisation of a coordinator's computer between who can open each folder and who should. The access check removes access it may remove and alerts every coordinator. | A link open to anyone is removed. |
| misplaced copy | copia fuera de lugar | A copy of a file found in a folder with wider readers than the folder the file names. The first coordinator's computer that finds it removes it at once. | The coordinators' folder copied into the shared folder. |
| store | almacén | Where PACHA keeps everything it works with. The store is kept in two places, the cloud store and the local store. | Media, answers, people and settings. |
| cloud store | almacén en la nube | The organisation's shared copy of the store: folders at the storage provider it chooses and pays for, reached through rclone. People sign in with their storage accounts, so PACHA needs no identity service. | Folders in a cloud drive. |
| local store | almacén local | The copy of the records and media a person works on, kept on her computer for speed. | Her laptop copy. |
| coordinators' folder | carpeta de coordinadores | The cloud folder shared only with coordinators. The coordinators' folder holds what only they see: exact coordinates, locality names, contact details and restricted values. | Exact station positions. |
| shared folder | carpeta compartida | The cloud folder shared with every member: media without GPS, answers, batches, models, datasets and the signed configuration. Every member can read it outside PACHA. | Generalised positions and display names. |
| shared drive | unidad compartida | A Google Drive space that belongs to an organisation. The shared drive holds at most 500,000 items and PACHA warns coordinators at 80 percent ([D-890](decisions.md#phase-2-requirements-september-to-november-2026)). | A drive owned by the organisation. |
| answer copy | copia de respuesta | A record of Synchronisation and membership that carries one earlier answer to a restricted field into the folder that the field's readers admit, and names that answer by its fingerprint. | The copy that a coordinator's computer writes into the coordinators' folder when she restricts a field. |
| third folder | tercera carpeta | The cloud folder shared with coordinators, experts and specialists, which holds the values of each restricted field they may see. It exists only once a restricted field is opened to them. | A restricted behaviour field opened to experts. |
| States of person | Activa, Inactiva | Active becomes Inactive when a coordinator sets her inactive, and returns when a coordinator grants a role again. | A returning member is Activa. |
| States of role grant | Concedido, Vencido, Retirado | Granted becomes Expired when a specialist's end date passes, or Withdrawn when a coordinator removes the role. | The end date of a specialist passes. |

## BC3 Models and datasets

Models and datasets registers models, builds dataset versions from people's answers, trains, evaluates and accepts models. The following table gives its terms:

| Term | Spanish screen word | Definition | Example |
|---|---|---|---|
| model | modelo | A detector or classifier, imported or trained here, that produces proposals. PACHA trains no detector in version 1, so a detector enters by import ([D-922](decisions.md#phase-2-requirements-september-to-november-2026)). Its weights may be deleted once superseded or rejected, and its record never is. | A species model, version 3. |
| detector | detector | A model that finds animals, people and vehicles in media and draws their boxes. The detector's job is «Tipo de observación». | MegaDetector v6. |
| classifier | clasificador | A model that names the values of a field on the boxes a detector draws. | A species classifier. |
| tracker | seguidor | The program that follows each animal from frame to frame and gives it one number for the whole clip. | One track number per animal in a clip. |
| field model | modelo de campo | A model that proposes the value of one observation field for each animal from its crops, and draws no box. Only the detector and the species model always run. | A sex model that runs after the species. |
| current model | modelo actual | The model in use for one job, one at a time for each job. Annotators see its proposals. | The detector and the species model. |
| comparison model | modelo de comparación | An Accepted model that an expert sets beside the current species model, so annotators see where they disagree. The comparison model has no vote ([D-938](decisions.md#phase-2-requirements-september-to-november-2026)). | A second species model. |
| set the current model | fijar el modelo actual | The act that makes a model current for its job. The model it replaces becomes Superseded. | An expert sets a tested model current. |
| imported public model | modelo público importado; su marca, sin probar | A model imported from a named public source. It may be made current before any test, carries the mark «sin probar» and never labels anything by itself. | A public detector in use before a test. |
| local-use-only model | solo para uso local | A model registered with a licence that forbids redistribution or commercial use, or an unknown licence. The local-use-only model never travels with PACHA or its exports. | A model under a research-only licence. |
| provenance | procedencia | Where a model came from: the training run that produced it, or the source it was imported from, with its version and licence. | "Imported from a public source". |
| licence | licencia | The terms under which an imported model may be used and redistributed, recorded at import. | Non-commercial. |
| architecture | arquitectura | The design of a network, which a training run can train from scratch. Architectures come with PACHA, and users cannot upload network code ([D-848](decisions.md#phase-2-requirements-september-to-november-2026)). | EfficientNetV2-S. |
| fine-tuning | ajuste fino | Training that starts from a base model and swaps its last layer for one output per category of the dataset version. | A base model fine-tuned onto 9 categories. |
| model size | tamaño del modelo | How many numbers a model adjusts while learning. A setting of a training run. | Compact or extra large. |
| input size | tamaño de entrada | The width to which PACHA shrinks a photo before the model sees it, usually 640 pixels. | 640 pixels. |
| batch size | tamaño de lote | A setting of a training run: how many images the loop feeds the network in one step. Not a batch of work. | 16 images. |
| epoch | época | One pass of the training loop over the whole training set. «Épocas» is the most a run may train. | 30 epochs. |
| learning rate | tasa de aprendizaje | How far the weights move at each step. The learning rate climbs over 3 epochs, then falls along a half cosine. | A top rate of 0.0003. |
| early stopping | parada temprana | A run stops after a set number of epochs without a new lowest validation loss, 10 by default. Counting starts only once the rate has fallen below half its top ([D-923](decisions.md#phase-2-requirements-september-to-november-2026)). | A run stops at epoch 40. |
| checkpoint | punto de control | The single file a training run keeps and overwrites after each epoch: last state, best weights and the count of epochs without improvement. | «Reintentar» continues from it. |
| training run | ejecución de entrenamiento | One attempt to train a model on a dataset version with one configuration. The training run trains in epochs, measures each on the validation stations and keeps the best weights. | A run that fine-tunes a species model. |
| experiment series | serie de experimentos | A set of training runs on one dataset version, on growing shares of its training tracks or stations. | Runs on 25%, 50% and 100% of the tracks. |
| training set | conjunto de entrenamiento | The media a model learns from: whole sequences of the stations the version does not hold back. | Sequences of 12 stations. |
| test set | conjunto de prueba | The media a model is tested on: every photo and video of the held-back stations. | Four stations the model never saw. |
| dataset version | versión del conjunto de datos | A record of exactly which media and observations went into a training run, so the run can be repeated. The dataset version is immutable save for a blanked value and identified by the hash of its manifest. | A version with 3 target fields. |
| line of versions | línea de versiones | The dataset versions that extend one another and keep the first version's test stations, so their scores compare. | Versions 1 and 2 of one line. |
| core score and extended score | cifra núcleo y cifra ampliada | The two scores of a model trained on a version that extends an older one: the core score on the older test stations and the extended score on all of them. | A score on 4 old stations and one on 5. |
| held-back deployment | despliegue reservado | A deployment a version keeps out of training, so the model is scored on places it never saw. PACHA draws whole stations at random. | Every deployment at a held-back station. |
| station placement | ubicación de la estación en la versión | Where one version puts one station: its group and its place in the random order. | Station ST03 in group 2. |
| carried field | campo incluido | One observation field a version carries, as a target it checks or riding along. | Species as a target, sex riding along. |
| held medium | archivo de la versión | One medium as a version holds it, with the station it stood at when the version was saved. | A photo at ST03. |
| excluded medium | archivo excluido | One medium a version left out, with the reason. | A medium in the recycle bin. |
| detector use | uso del detector | One detector at one detection threshold as it drew boxes of one version. | A detector at 0.2. |
| target field | campo objetivo | A field a model trained on a version will learn, chosen when the version is generated. | The species. |
| label (of a dataset version) | etiqueta (de una versión del conjunto de datos) | The value of a target field that a version freezes for training. | "Tapir" for one track. |
| category decision | decisión por categoría | What the actor decided for one category of a target field in one version. | Keep a rare category. |
| leakage | fuga de datos | The same station, sequence, track or trigger, or near-duplicate media, on both sides of the split. PACHA splits by whole stations so it cannot happen. | A random split of photos lets a model learn a background. |
| negative (example) | ejemplo negativo | A training example with nothing to find. Negatives teach the detector what not to detect and never train the classifier. | A box on a leaf corrected to blank. |
| validation stations | estaciones de validación | The stations of group 2 of a version's five groups, on which every run measures each epoch and never trains. | 4 validation stations. |
| seen and unseen stations | estaciones vistas y no vistas | Seen: the stations a model learned from. Unseen: the held-back stations on which neither the model nor its chain of base models trained. | The gap between the two shows how far a model learned the sites. |
| not tested at a new place | no se probó en un lugar nuevo | The mark on a category recorded at a single station, so no test can show its result at a new place. | A rare species at one station. |
| cross-validation by station | validación cruzada por estación | A test of how far a score can be trusted, design B: stations split into five groups, each held out once. The spread of the five scores is reported. | Five scores with their mean. |
| stress test | prueba de estrés | A harder test, never the headline: each locality held out in turn, or the latest survey. | Hold out one reserve. |
| evaluation | evaluación | One record of how a model does on the organisation's own cameras: seen and unseen stations, a recommended verdict and, after review, the verdict. The evaluation keeps every prediction, so later measures need no new run. | An evaluation of a new species model. |
| prediction | predicción | What a model answered on one test item, as an evaluation keeps it. Not a proposal. | A detector box on a test photo. |
| box prediction | predicción de caja | A detector's box on one test photo, with its score. A test photo with none is a photo where the detector found nothing. | A box at score 0.35. |
| crop prediction | predicción de recorte | A classifier's answer for one test crop: its five most probable categories and the people's answer. | Tapir 0.9, bear 0.05. |
| predicted category | categoría predicha | One of the five most probable categories of a crop prediction: the model's category, the value it mapped to and its probability. | "Tapir" at 0.9. |
| metrics | métricas | The figures that say how well a model did on the test set: top-1 accuracy, confusion matrix, precision, recall, F1, which combines precision and recall, and calibration. Every figure is judged on its 95% interval. | Recall of 0.97 for tapir. |
| category metric | métrica por categoría | One row of precision, recall and F1 for one category, measured at each epoch. | Tapir at epoch 12. |
| field metric | métrica del campo | The validation figures of one learned field at one epoch. | The species field at epoch 12. |
| count ratio | razón de conteo | Animals of one category a model counts divided by those experts count on the same sequences. Above 1 the model overcounts. | 1.15 for deer. |
| expected calibration error | error de calibración esperado | How far a model's stated confidence is from its real accuracy, averaged over bins. The acceptance target is at most 0.05. | 0.03. |
| calibration temperature | temperatura de calibración | One number that divides a model's raw scores so confidence matches accuracy. Not the calibration of people's reliabilities. | 1.4. |
| correction | corrección | A human disposition that disagrees with the machine, kept as the pair of the machine's answer and the human answer. A confirmation is not a correction. | A proposed deer becomes a tapir. |
| accumulated corrections | correcciones acumuladas | All corrections since the current model was set current, summarised per species and deployment. Retraining reads them. | 600 corrections since version 3. |
| correction rate | tasa de corrección | The share of the model's suggestions that people changed, per category and month or per deployment. The correction rate shows where a model is weak. | A species corrected 61% of the time. |
| alert line | línea de alerta | The number of corrections in a month at which a category rings the retraining alarm: the smallest that chance reaches less than 0.135% of the time. The alarm only recommends. | 10 corrections in 50 suggestions. |
| retrain | reentrenamiento | The training chain run again on a new dataset version with the accumulated corrections. PACHA recommends it on two grounds only: an alert line reached or an unknown species at 150 crops ([D-844](decisions.md#phase-2-requirements-september-to-november-2026)). | A retrain after an alarm. |
| retraining request | solicitud de reentrenamiento | A stored, signed record of who asked for retraining, when, on which summary and for which scope. The retraining request is «Pendiente» until a version names it. | A practitioner's request. |
| retraining scope | alcance del reentrenamiento | What a request asks the next version to cover: surveys, deployments, a period and target fields. | Two surveys and the species field. |
| request withdrawal | retiro de la solicitud | A practitioner's withdrawal of a retraining request, with her reason. | The model changed meanwhile. |
| verdict | veredicto | The expert's judgement on an evaluation. PACHA's own recommendation is one more figure on the table. | "Worth accepting". |
| recommended verdict | veredicto recomendado | PACHA's recommendation on whether a model is worth accepting: «Vale la pena aceptarlo», «No vale la pena» or «No hay evidencia suficiente». The recommended verdict never decides. | Targets straddle their line. |
| acceptance target | objetivo de aceptación | One figure an evaluation is held to at the unseen stations, judged on its 95% interval: it passes, fails or reads «sin evidencia suficiente». | Animal recall of at least 0.98. |
| judged target | meta juzgada | One version of an acceptance target as one evaluation was judged on it, with the outcome. | Calibration error, passed. |
| minimum of test tracks | mínimo de pistas de prueba; en pantalla, muy pocos datos | The fewest test tracks a category needs for the F1 test, 55 by default. A category below it is listed apart and does not block the verdict. | A category with 30 tracks. |
| automated category | categoría automatizada | A category whose labels PACHA uses by itself in analyses at the «Solo modelos» level, marked «solo modelo». It needs thirty test tracks and a proven precision of 0.95, and automation never makes a field Final. | Tapir at precision 0.97. |
| accepted category | categoría aceptada | What an acceptance records for one category: its threshold, its precision at the test stations and whether it is automated. | Threshold 0.6, automated. |
| model decision | decisión sobre el modelo | An expert's decision on a registered model: its acceptance or its rejection. | One decision per model. |
| acceptance of a model | aceptación de un modelo | An expert's acceptance of a model on one evaluation, with each category's threshold and the targets in force. | Accepted on evaluation 12. |
| rejection of a model | rechazo de un modelo | An expert's rejection of a model, with her reasons. | A model that fails the targets. |
| automation withdrawal | retiro de la automatización | An expert's withdrawal of one category's automation from an Accepted model, with her reasons. | The category becomes a suggestion. |
| detection threshold | umbral de detección | The score above which a detector's box counts as a detection. An expert sets it per detector; the default for MegaDetector v6 is 0.2, the benchmark's choice ([D-965](decisions.md#consensus-and-review)). | A box at 0.15 is "nothing found". |
| inference run | ejecución del modelo | One run of one model per job over what a person selected or over a card just imported. Each sequence runs once per model version. | A run over a new card. |
| model use | uso del modelo | One model as one inference run used it: current or comparison, tested or not, at what threshold. | A run with an untested detector. |
| job kit | kit de trabajo | A script PACHA gives the ML practitioner for the job queue of a high-performance computer (HPC). The job kit runs the worker and writes results with the task's identifier and checksums. | An .sbatch file. |
| States of model | Registrado, Aceptado, Actual, Reemplazado, Rechazado | Registered: known, not judged; Accepted: an expert trusts it; Current: in use for its job; Superseded: another model became current; Rejected: not trusted. | Aceptado to Actual when set current. |
| States of training run | Configurada, En cola, En ejecución, Interrumpida, Finalizada, Fallida | Configured: not started; Queued: waits for hardware or for the training pack ([D-1090](decisions.md#the-model-and-how-it-is-reviewed), [D-1096](decisions.md#design-points-fixed-before-the-code)); Running; Interrupted by a stop nobody chose; Finished with a model; Failed with its reason. | A crash leaves it Interrumpida. |
| States of evaluation | En cola, En ejecución, En un HPC, Interrumpida, Finalizada, Fallida | Queued waits for hardware and, for an evaluation that trains, the training pack ([D-1096](decisions.md#design-points-fixed-before-the-code)); Running; Out on an HPC when sent in a job kit; Interrupted by a stop nobody chose, back to Queued by «Reintentar»; Finished; Failed. | Sent in a job kit: En un HPC. |
| States of inference run | En cola, En ejecución, Esperando espacio, En un HPC, Interrumpida, Finalizada, Fallida | As an evaluation, plus Waiting for room while the disk is full. | A full disk: Esperando espacio. |
| States of retraining request | Pendiente, Atendida, Retirada | Pending becomes Answered when a version names it, or Withdrawn by its practitioner. | Pendiente again when that version is deleted. |

## BC4 Field register

The Field register keeps the record of field work: cameras and their events, stations, surveys, visits and the deployments it rebuilds from them. The following table gives its terms:

| Term | Spanish screen word | Definition | Example |
|---|---|---|---|
| camera | cámara | One camera trap the organisation uses, known by the label written on it. | CAM 205. |
| camera event | evento de la cámara | One dated thing that happened to a camera, from which its state follows. | «Retrieved and failed» on 2 June. |
| camera make | marca de cámara | A camera manufacturer on the list the coordinator extends. | Browning. |
| camera model | modelo de cámara | A model of one make on the list the coordinator extends, make first. | A trail-camera model of that make. |
| camera spelling | grafía de la cámara | One way the field register writes a camera's name, kept so the next register finds the camera. | «CAM205» for CAM 205. |
| cameraID / cameraModel | ID / Modelo de la cámara | Identifier and manufacturer-model of the device. Make and model are optional and chosen from two lists. | ID "CAM 205". |
| owner | dueño | Who owns a camera. Optional, chosen from the owners recorded or typed. | A partner project. |
| memory card | tarjeta de memoria | One memory card the organisation owns, known by the id written on it. | Card 14. |
| cameraDelay | Demora de la cámara | The interval after a detection during which further activity is ignored, recorded with the camera settings of each deployment. PACHA estimates it from the card when nobody recorded it. | 10 seconds. |
| setupBy | Instalado por | Who installed the camera. | A field technician. |
| field technician | técnico de campo | The person who installs, services and retrieves cameras. Not an actor of PACHA since [D-388](decisions.md#phase-2-requirements-september-to-november-2026): she fills the deployment form in Epicollect, which PACHA imports. | A ranger with a phone form. |
| deployment | Evento de muestreo | One camera at one station for one continuous period, from placement to retrieval, with the start and end that give trap-nights. It may belong to several surveys, each counting only its own nights ([D-609](decisions.md#phase-2-requirements-september-to-november-2026)). | CAM 205 at ST03 from 1 March to 12 May. |
| deploymentStart / deploymentEnd | Inicio / Fin del Evento de muestreo | When the deployment began and ended. The one continuous period behind every trap-night. | 1 March and 12 May. |
| deployment group (deploymentGroups) | grupo de eventos de muestreo | The deployments of one station: those of a camera replaced by another the same day, and a new deployment after a theft, a loss or a retrieval. Camtrap DP's deploymentGroups. | Two cameras that succeeded each other at ST03. |
| timestampIssues | Problemas con las fechas | True when a deployment's timestamps have problems that cannot be fixed. | A clock that failed. |
| station | estación | A point of the study area where one or two cameras stand, and the test unit of a dataset version. Effort counts per station, so two cameras at one station count once. | ST03. |
| generalised position | posición generalizada | A location's position rounded to about 1 km, or about 11 km at a protected station. Everyone who is not a coordinator sees only this. | A station shown at 1 km. |
| height band | banda de altura | A location's height in a band of 500 m, which the shared folder holds. The height to 100 m stays with coordinators. | 4,000 to 4,500 m. |
| protected station | estación protegida | A station where an answer or a program's guess named a sensitive species. The protected station counts as protected from the first such answer and stays protected ([D-949](decisions.md#privacy-and-storage): what was published before cannot be recalled). | Shown at about 11 km. |
| locality | localidad | A named area of the organisation's archive that holds several stations. Only coordinators see its name. | A reserve with six stations. |
| habitat | hábitat | A kind of place a station stands in, known to members by number only. | Páramo. |
| survey | campaña | A campaign of deployments run together over one period with one design. The survey is the unit over which effort is summed and detection rates are reported. | The 2026 dry-season survey. |
| contributor | colaborador | A person or institution credited in a survey, chosen among members or typed by hand. | A partner project. |
| sampling design | diseño de muestreo | The design of a survey, one of Camtrap DP's values. A package holds one design, so surveys of different designs give one package each ([D-766](decisions.md#phase-2-requirements-september-to-november-2026)). | Targeted. |
| simpleRandom | aleatorio simple | A sampling design that places each camera at a random point of the study area, independent of the others (Camtrap DP, after Wearn and Glover-Kapfer, 2017). | 20 stations at points drawn at random inside a reserve of 50 km². |
| systematicRandom | aleatorio sistemático | A sampling design that draws one random start and then places the cameras on a regular pattern from it (Camtrap DP). | A grid of stations 2 km apart, whose first corner falls at a random point. |
| clusteredRandom | aleatorio por conglomerados | A sampling design that places groups of nearby cameras, called clusters, at random points of the study area (Camtrap DP). | Five clusters at random points, each of four cameras 200 m apart. |
| experimental | experimental | A sampling design that places the cameras to measure the effect of a change, comparing sites before and after it and against sites without it (Camtrap DP). | Ten stations beside a new road and ten in forest without one, run before and after the road opens. |
| targeted | dirigido | A sampling design that places the cameras where a target species or area is most likely to show, often on trails or with bait, so the places are not random (Camtrap DP). | Stations on game trails and at salt licks that a deer species visits. |
| opportunistic | oportunista | A sampling design without a plan of locations: the cameras, usually few, go where a visit allows (Camtrap DP). | Three cameras set beside a refuge during a visit for another task. |
| feature type | tipo de rasgo (featureType) | The Camtrap DP featureType of a deployment. PACHA derives one value, carcass, when a visit found or supplied one. | A bait carcass. |
| carcass | carroña | A carcass found or supplied at a visit, which sets the deployment's featureType and baitUse. | A carcass supplied at placement. |
| purpose | propósito de la visita | A reason for a visit on the list the field form offers. | Bait or carcass check. |
| visit | visita | One visit of the field team to a deployment: placement, revision, retrieval, swap or relocation. Each visit changes the camera's state and the deployment's dates. | A retrieval on 12 May. |
| revision | revisión | One card retrieved at a service visit while the camera stays in place. The revision imports into the same deployment, which stays Active. | Revision R1 of a deployment. |
| Epicollect connection | conexión con Epicollect | The link from PACHA to the organisation's Epicollect5 project, where technicians fill the deployment form. PACHA only reads it, since Epicollect's interface is read-only. | A coordinator connects the form once. |
| Epicollect entry | entrada de Epicollect | The Epicollect entry a visit was read from. | A retrieval entry uploaded that evening. |
| kept answer | respuesta conservada | An answer of the field form that PACHA keeps as written without reading a meaning from it. | A note on the weather. |
| control photo | foto de control de hora | A photo of the camera's screen, or of a phone showing the time, taken at installation, at each revision and at retrieval, which lets anyone measure the camera clock's error. At a revision the team takes it after correcting the clock ([D-1036](decisions.md#the-model-and-how-it-is-reviewed)). [D-1086](decisions.md#design-points-fixed-before-the-code) keeps this term and retires "time-check photo". | A photo of the camera screen next to a phone. |
| camera setup | instalación de la cámara | A mark on media that show the team installing, checking or retrieving the camera: the control photos. Camtrap DP records it as cameraSetupType. | Team photo at placement. |
| clock offset | desfase del reloj | The difference between a camera's clock and the true time at a control photo or on arrival at a visit. Import corrects the files between two such errors. | 3 minutes fast. |
| period without work | periodo sin trabajar | Days inside a deployment when its camera did not work, left out of the effort. The period without work runs from the last moment the camera is known to have worked to the visit that found it off. | A camera found off at a revision. |
| worked without data | trabajado sin datos | The nights of a card that was lost or cannot be read: the camera worked, but no photo came back. These nights stay out of effort and rates. | A lost card of 20 nights. |
| retrieved and working | Retiro, funciona | A camera's event when it returns working: Deployed to Registered, which ends its deployment. | A routine retrieval. |
| retrieved and failed | Retiro con falla | A camera's event when it returns failing: Deployed to Faulty, which ends its deployment. | A flooded camera. |
| undo the last event | deshacer el último evento | A coordinator's correction of a camera's last event, recorded as a correcting event. Both events stay in the history. | A retrieval typed by mistake. |
| restore | restaurar | To bring back a deleted camera, deployment or survey. PACHA names each conflict with its proposed fix and restores only when the coordinator confirms. | A deleted survey. |
| sampling effort | esfuerzo de muestreo | How much looking was done, measured in trap-nights. The sampling effort is derived, never stored, and corrects counts for how many cameras ran for how long. PACHA reports it only pooled over a survey. | 10 cameras for 41 nights. |
| trap-night | noche-trampa | One night of sampling at a station, counted once when at least one camera worked. The following nights stay out: periods without work, nights worked without data, nights marked «hora no recuperable» and nights of a card in «Papelera» or erased. | 410 trap-nights. |
| camera operation matrix | matriz de operación de cámaras | A table with a row per deployment and a cell per day, marked working, failed, worked without data, «hora no recuperable» or not deployed. Effort is counted from it. | One row per deployment. |
| States of camera | Registrada, Desplegada, Dañada, Perdida, De baja | Registered: available; Deployed: recording; Faulty: awaits repair; Lost: not found; Retired: withdrawn for good. Recovery returns a lost camera to Registered or Faulty. | A retrieved camera is Registrada again. |
| States of deployment | Activo, Finalizado, Ingerido, Archivado | Active accrues trap-nights; Ended: card retrieved or camera lost; Ingested: the card's media are imported; Archived: a duplicate copy exists elsewhere. | Finalizado until the card is imported. |
| States of kept answer | disponible, en la Papelera, borrada | Available goes to the recycle bin on a coordinator's «no» to the yearly line. From the bin it returns within the days allowed, or is erased when they end. | An old form answer in the bin. |

## BC5 Media

Media brings each card's photos and videos into the store, fingerprints them, groups them into sequences and keeps them safe through verified backups. The following table gives its terms:

| Term | Spanish screen word | Definition | Example |
|---|---|---|---|
| media | Archivo multimedia | One image or video file. The word covers both, which "image" never did. | A photo or a 15-second clip. |
| card | tarjeta | One stay of a memory card in a camera, from the visit that put it in to the visit that took it out, imported into one deployment. | Card ST03_R1. |
| card medium | archivo de la tarjeta | One image or video file a camera wrote, imported from its card. | IMG_0437. |
| discarded card | tarjeta descartada | The record by which a computer withdraws the records of a card import that it cancelled, once a record file had carried them. Every computer stops counting the records it names. | A cancel at file 900 names the 400 records already sent. |
| card failure | falla de la tarjeta | The record that one card was lost or cannot be read, with the reason. | A corrupted card. |
| brought photo | foto traída | A photo an expert brings from outside PACHA as a reference photo. | A ranger's photo of a bear flank. |
| still | foto | A single photograph. Each trigger of the organisation's cameras takes three, one second apart. | Three stills per trigger. |
| clip | video | The short video a trigger records after its stills. The clip stays whole in the store. | A 15-second clip. |
| saved frame | fotograma guardado | A frame of a clip kept as an image because it carries a box, linked to its clip and instant. | Frame 4 of a clip. |
| trigger | disparo | One firing of the camera, producing a burst of media. | Three stills and a clip. |
| sequence | secuencia | One firing of the camera: the burst of media it produced, grouped by the grouping interval. | ST03_R1-0437. |
| grouping interval | intervalo de agrupación | The gap between two firings below which import groups them into one sequence, 30 seconds by default. The grouping interval differs from the independence interval of analysis. | 30 seconds. |
| time-lapse | intervalo fijo | Camtrap DP captureMethod timeLapse: images at fixed intervals. Each photo is a sequence of its own. | A photo every hour. |
| captureMethod | Método de captura | How the file was captured: activityDetection or timeLapse. | activityDetection. |
| day or night (sequence) | día o noche | Whether a sequence was recorded by day or night, computed from its media's timestamps and its deployment's coordinates and never stored. | A sequence at 02:10. |
| arrival photo | foto de llegada | The last file a camera recorded before a visit's control photo, which often shows the team arriving. Import finds it itself in two cases ([D-1094](decisions.md#design-points-fixed-before-the-code)). | The team at the camera. |
| confirmed photo time | hora comprobada | A photo's time that PACHA trusts: a card's first photos, or a later photo once no control photo, answer or arrival photo disagrees. Not the checked time of an action. | A time that matches the form. |
| unrecoverable time | hora no recuperable | The mark on media whose times import cannot rebuild after a clock failure. Those nights stay out of effort and analyses by time. | Two control photos with different errors. |
| lost medium | medio perdido | A medium whose file is damaged or missing with no copy left anywhere. The medium's record stays. | A file lost with its card. |
| unverified media | multimedia sin verificar | Media whose copy did not complete during import. A later import of the same card completes them without duplicates. | A card pulled out during copy. |
| sequence in repair | secuencia en reparación | A sequence one of whose media will not open, even when fetched again. A coordinator restores the file from the verified backup. | A corrupted photo. |
| backup | copia de respaldo | A second copy of the organisation's media and record files, verified file by file and kept where the local store cannot fail with it. | A copy on an owned disk. |
| backup place | lugar de respaldo | A disk or cloud account the organisation owns, recorded with the coordinator who keeps it. | A disk in a coordinator's office. |
| backup password | contraseña de respaldo | The password with which each backup locks the coordinators' part of the data. Coordinators keep it apart from the disk. | Kept on paper in a safe. |
| verified copy | copia verificada | One medium's copy on one backup place, checked against the medium's fingerprint. | A photo's copy on disk 1. |
| restore from a backup | Restaurar desde un respaldo | What a coordinator does when media or the whole cloud folder are gone; PACHA checks each file as it comes back. Not the restore of a deleted record. | The cloud folder was deleted. |
| free space | Liberar espacio | A coordinator removes from her computer the local files of chosen deployments, each checked again before it goes. Every media record stays. | A laptop disk is full. |
| without a local copy | sin copia local | The mark on a medium whose file this computer does not hold while the cloud store keeps it. The computer fetches it again when needed. | After «Liberar espacio». |
| recycle bin | Papelera | Where a coordinator sends a file, card or deployment's media, with her reason, before erasure. The files wait 30 days, a setting, and stay restorable. | A card imported by mistake. |
| erase a file | Borrar el archivo | A coordinator's act, with a reason, that erases a medium's file; the record stays, marked «borrado». An erasure cannot be cancelled. | Harmful content. |
| retain (a file) | retener | A coordinator's mark that moves a file into the coordinators' folder when the law requires keeping it. | A file under a legal hold. |
| States of media | disponible, sin verificar, ilegible, perdido, en la Papelera, borrado, retenido | Unverified becomes available when the store's hash matches; available can become unreadable, in the recycle bin, erased or retained. Unreadable returns by restore or becomes lost. | A restored file is disponible. |

## BC6 Publication and analysis

Publication and analysis reads the whole corpus at a chosen evidence level to export Camtrap DP packages and compute analyses. The module computes results and never stores them. The following table gives its terms:

| Term | Spanish screen word | Definition | Example |
|---|---|---|---|
| event / eventID | Evento de registro | Camtrap DP's name for PACHA's sequence: several media grouped and classified as one record. | One burst of three stills. |
| evidence level | nivel de evidencia: Donde varios coincidieron, …y lo que revisó una experta, Todo lo que alguien anotó, Solo modelos | What a dataset version, analysis or export requires of its observations: Final fields only, plus expert answers, every human answer, or model-only. The level is written into the result and never stored, and a dataset version never uses the model level. | A report at Final fields only. |
| harmonization | armonización | Bringing camera-trap data from different sources under one standard so it can be compared and published: the conversion to Camtrap DP. An act of export, never of storage. | An export for GBIF. |
| published package | paquete publicado | One Camtrap DP package published from PACHA, kept for its version number and the package it replaces. | Package version 2. |
| observation tag | etiqueta de observación | Camtrap DP observationTags: where a value with no column of its own is written. | An organisation's own field. |
| public mode | modo público | A view of the map and its exports for a report or screenshot: every station at about 11 km, location names hidden and random identifiers for stations. | A screenshot for a newsletter. |
| internal package with exact places | paquete interno con coordenadas exactas; en pantalla, interno: coordenadas exactas | A package not for publication into which a coordinator put exact places. PACHA locks every file with a password. | A package for a protected-area authority. |
| internal package with people | paquete interno con personas; en pantalla, interno: personas | A package not for publication that holds media showing people, locked whole with a coordinator's password. | A package for staff training. |
| exported report | informe exportado | A report an expert exports to share: a PDF to read and a spreadsheet to reuse, each stamped with its date, survey, evidence level and methods. The exported report never changes. | A detection-rate report. |
| independent detection | detección independiente | An event counted once for abundance, separated from the next by an independence interval. Not the same as a sequence. | Ten sequences of one animal count once. |
| independence interval | intervalo de independencia | The gap after which the next sighting of a species counts as a new detection, 30 minutes by default. The independence interval is chosen for each analysis. | 30 minutes. |
| detection rate | tasa de detección | Independent detections per 100 trap-nights, pooled over a survey; descriptive, never an estimate of abundance. Its interval resamples whole stations, and no rate is computed over fewer than two stations with effort. | 5 per 100 trap-nights. |
| relative abundance index | índice de abundancia relativa | Independent detections divided by sampling effort, per hundred trap-nights. A comparison figure, never a count of animals. | Site A scores twice site B. |
| detection history | historial de detección | For one species, a row per site and a column per occasion, marked 1, 0 or blank. The input of occupancy models, exported to R. | 0, 1, 1, blank. |
| capture history | historial de capturas | For each identified individual, the cameras and occasions at which it was detected. With the camera file it feeds spatial capture-recapture. | Individual 7 at cameras 2 and 5. |
| naive occupancy | ocupación ingenua | The share of deployments with effort where a species was detected at least once. The naive occupancy underestimates true occupancy, so it carries a warning. | 4 of 10 deployments. |
| overlap coefficient | coeficiente de solapamiento | The share two daily activity curves have in common, from 0 to 1, with a bootstrap interval. | Bear and people at 0.4. |
| sample coverage | cobertura de muestreo | An estimate of how complete a species inventory is, from 0 to 1. Surveys are compared at equal coverage. | 0.92. |

## BC7 Desktop shell

The Desktop shell hosts every module's screens in one window. The shell runs and lists background work, gathers notices and updates PACHA. The following table gives its terms:

| Term | Spanish screen word | Definition | Example |
|---|---|---|---|
| background work | trabajo en segundo plano | The long operations PACHA runs while a person does something else, none failing silently. PACHA lists each within 1 second of its start and shows progress for any longer than 5 seconds. | An import of a season's cards. |
| queue (of heavy tasks) | cola; su estado, En cola | The line of heavy tasks that wait for one computer, each starting by itself when the one before ends ([D-826](decisions.md#phase-2-requirements-september-to-november-2026)). Not the review queue. | An evaluation waits behind a training run. |
| version record | registro de versión | The record of a new version of PACHA that the shared folder holds; PACHA reads it to learn what changed, downloads the version in the background, checks its signature and installs it at the next start. The release record of an export is another thing ([D-1097](decisions.md#design-points-fixed-before-the-code)). | An update offer at start. |

## Retired words

The following table lists the words to stop using and what to say instead:

| Stop saying | Say instead | Why |
|---|---|---|
| label | observation | The word named the standard's observation. The word survives in "label of a dataset version" ([D-1054](decisions.md#the-model-and-how-it-is-reviewed)). |
| image | media | Half the files are video. |
| proposal (as an object) | observation with classificationMethod = machine | A proposal is a kind of observation. |
| confidence | classificationProbability | Retired for the annotator's doubt only, which a flag, an unknown or a coarser rank expresses. On the model side, confidence threshold and model confidence keep the word. |
| human (bare word) | shows a person, or classified by a person | observationType = human and classificationMethod = human mean different things. |
| grouping window | cameraDelay, or the visit interval | Two different intervals shared one name. The camera's delay is a property of the deployment. |
| deploy the model, active model | set the current model, current model | Deployment means only the camera deployment ([D-206](decisions.md#phase-2-requirements-september-to-november-2026)). |
| per-class metric, class | category metric, category | Class means a class of the Unified Modeling Language (UML) in the analysis documents. |
| suspended deployment, deployment interval | one deployment with a period without work | A camera found off keeps one deployment ([D-648](decisions.md#phase-2-requirements-september-to-november-2026)). |
| observation store, working store | cloud store, local store | Each holds records as well as media. |
| keyframe | placed box | A word of video editing. |
| out of frame | no longer seen | In Spanish, cuadro also names a clip frame. |
| settle | become Final | The documents wrote both for one thing. |
| time-check photo | control photo | One photo had two words ([D-1086](decisions.md#design-points-fixed-before-the-code)). |
| recognition file, results-only model | none | UC-03 was retired ([D-481](decisions.md#phase-2-requirements-september-to-november-2026)): no results made by other tools enter PACHA. |
| unknown (as a state), coarser rank (as a state) | observationType = unknown, scientificName at a higher taxon | The standard makes them values of a field, not states. |
| Pending, Flagged, Verified, Corrected (answer states) | Current; an answer with a flag; an expert's answer; an expert's answer, or Superseded for one's own earlier answer | A flag is a mark on an answer. Only a person's own newer answer replaces her earlier one ([D-241](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Classified, Blank, Unresolved, Unworked (sequence states) | Open; Open or Final with a blank answer; Open with disagreeing answers; Unannotated | The consensus rule decides a field's state ([D-241](decisions.md#phase-2-requirements-september-to-november-2026)). |
| place (in a batch) | a batch on offer | A batch stays on offer until all its sequences are complete ([D-234](decisions.md#phase-2-requirements-september-to-november-2026)). |
| outlier | none | The word served bulk tagging, which [D-243](decisions.md#consensus-and-review) retired: every sequence is answered on its own. |
| Kuntur | PACHA | The working name until 1 September 2026 ([D-145](decisions.md#phase-2-requirements-september-to-november-2026)). |
