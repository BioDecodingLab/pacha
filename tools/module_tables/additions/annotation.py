"""The columns and tables that Annotation's code keeps beyond its class diagrams.

Entries follow the sorted order of their tables' names, and a second addition of one table
follows the first, since its columns follow the first's.
"""

from typing import Final

from tools.module_tables.additions.shared import (
    Addition,
    PartialIndex,
    flag,
    optional,
    required,
)
from tools.module_tables.columns import Column

# A person's unsaved work never leaves this computer and becomes a record only when she saves it
# (D-1050), so these tables stay out of the subscriber's REBUILT and a replay keeps their rows.
_UNSAVED_WORK: Final = (
    "the planner's ruling of 18 November 2026 under D-1114: a person's unsaved work on this "
    "computer is no record, so no replay clears it (D-1050, UC-02 E2)"
)

_FIELD_VERSIONS: Final = (
    "D-265 and D-580: a change of a field, a value or a number field's setting is a new record "
    "that supersedes the last one, and D-370: the version that arrives first counts"
)

_MATCHED_TRACKS: Final = (
    "the arbiter's ruling of 25 December 2026 under D-1114: the answers and boxes of two tracks "
    "that show one animal count on one of them, and each row keeps what its record names (UC-37)"
)


def _counts_on_its_animal(table: str, *further_indexes: tuple[str, ...]) -> Addition:
    """Keep the field that a row's record names while the row counts on another track's field.

    ``count_rows_elsewhere`` of ``pacha.annotation.sequence_fields`` writes the column.

    Args:
        table: The table.
        *further_indexes: The columns of each index that other reads of the table need.
    """
    note = "Optional[FieldOfASequenceId]: its record's, once matched"
    return Addition(
        table,
        _MATCHED_TRACKS,
        (optional("named_field", "TEXT", note),),
        indexes=(("named_field",), *further_indexes),
    )


_CATALOGUE_VERSIONS: Final = (
    "D-265 and D-580: a change of the catalogue is a new record that supersedes the last one, "
    "and D-370: the version that arrives first counts"
)

_BATCH_LOCK: Final = (
    "the planner's ruling of 19 November 2026 under D-1114: two acceptances in one millisecond "
    "give batch identifiers that start with the same instant, so a batch names the lock whose "
    "acceptance made it, and list_created_batches finds its batches by that name"
)

# Annotation's reactions to Media's records keep the facts of a medium's file and of a sequence's
# withdrawal that the batches need, because a reaction reads records and never Media's file
# (D-1056, D-1057). Each record of a medium is kept, so that a sequence's repair follows the
# records' times and not the order in which they arrive (D-371, D-694). Nobody answers from
# damaged media (D-301), and a withdrawn sequence leaves its batch (D-302, D-537).
_MEDIA_FACTS: Final = (
    "D-301, D-302 and D-537: a sequence in repair counts among no batch's work until its media "
    "open again, and a withdrawn sequence leaves the batches that hold it"
)

# At the second and third evidence levels an export takes, for a field that is not Final, what
# the consensus rule puts ahead (D-530). The rule exists once (D-1046), so the values and the
# number ahead lie beside the field's state, and no reader runs the vote again.
_AHEAD: Final = (
    "the planner's ruling of 3 December 2026 under D-1114: a field that is not Final keeps "
    "what the consensus rule puts ahead, which the second and third evidence levels take (D-530)"
)

# The Desktop shell reads whom a record concerns when it handles the record, which on a computer
# that catches up comes after Annotation handled every later one. The state of a field or of an
# escalation has then moved on, so Annotation notes, beside the state that a record changed, which
# record changed it (docs/design/desktop-shell.md, «Who each notice goes to»).
_WHOM_TO_TELL: Final = (
    "C52 of D-1079 and D-1091: the Desktop shell tells the people whom a record concerns as of "
    "that record's arrival, and a later record changes the rows that would name them"
)

# The experts answer the same Final sequences blind to measure their own error, and every computer
# draws them alike from arrivals, so no record carries a check (UC-47 V6, D-1085).
_EXPERTS_CHECK: Final = (
    "the planner's ruling under D-1114 on UC-47 V6: the record of set_experts_check carries the "
    "whole setting, and every computer starts each experts' check at the same arrival and draws "
    "the same sequences, one review batch for each expert taking part"
)

_FINAL_SEQUENCES: Final = (
    "QA-8 and UC-47 V6.1: a check starts once the organisation or a survey holds the number of "
    "Final sequences that the setting asks, counted from the fields that every computer holds"
)

# A coordinator shows the answers of a field on purpose, and the shown field then names the field
# and the person (A91), because the class diagram gives the association class only its time. The
# sequence and the mark of the whole sequence tell which of her answers close (D-744, D-1018).
_SHOWN: Final = (
    "D-744, D-782 and D-1018: a shown field links its field to the coordinator who showed it and "
    "says whether she showed the whole sequence"
)

# The consensus decides an animal's boxes and behaviour spans, no record carries them, and every
# computer derives the same rows from the records that arrived (C52 of D-1079).
_IN_FORCE: Final = (
    "D-366, D-687 and D-689: the vote puts one box of an animal on a photo, and one span of a "
    "behaviour, in force, and Annotation keeps them so that an effect compares with them"
)

# A release clears the hold of a hand-back that arrived before it, in either order of handing, so
# both keep their arrival (UC-05 V5, D-1091).
_BATCH_HOLD: Final = (
    "the arbiter's ruling of 24 December 2026 under D-1114: a counted hand-back for a problem "
    "with the media holds its batch off the offer, and a release that arrives later clears it"
)

ADDITIONS: Final[tuple[Addition, ...]] = (
    Addition(
        "annotation_batch",
        "D-265 and D-580: a change of a batch is a new record that supersedes the last "
        "one, so the batch keeps the record of its version in force for the next change; "
        "D-904 and D-805: it also keeps the fields that its first record asks, so the fields "
        "it asks now follow from those and from the versions of the fields, in any order; "
        "D-370 and C52 of D-1079: it says whether its record arrived, since a batch whose record "
        "waits is on its author's computer alone and frees no sequence there; D-868: it names the "
        "released set it was cut from, which that cut ends",
        (
            optional(
                "record",
                "TEXT",
                "Optional[RecordId]: the batch's last version",
            ),
            required(
                "recorded_fields",
                "TEXT",
                "frozenset[ObservationFieldId]: the fields the batch's first record asks",
            ),
            flag("arrived", "bool: its first record arrived; false while it waits"),
            optional(
                "cut_from",
                "TEXT",
                "Optional[PrioritisedSetId]: the released set it was cut from",
            ),
        ),
    ),
    Addition(
        "annotation_batch_version",
        "D-265, D-371 and D-694: two coordinators may release one batch on two "
        "computers, and a release may lose at its arrival, so the batch keeps every "
        "later version and every computer derives the same version in force from them",
        (
            required("id", "TEXT", "RecordId: the record of the version"),
            required("batch", "TEXT", "BatchId: the annotation batch it versions"),
            required("supersedes", "TEXT", "RecordId: the version it replaced"),
            flag("held_off_offer", "bool: the hold off the offer that it gives"),
            flag("counts", "bool: 0 once the arrival check refused it"),
        ),
        indexes=(("batch",),),
    ),
    Addition(
        "annotation_batch_version",
        _BATCH_HOLD,
        (optional("arrived_at", "TEXT", "Optional[DateTime] (D-1091): none while it waits"),),
    ),
    Addition(
        "answer",
        "D-265 and D-580: a later version of an answer holds the whole answer, "
        "its models too, and no class diagram keeps them, so the row keeps the list that "
        "the answer's first record names",
        (required("accepted_from", "TEXT", "frozenset[ModelId]: the models she accepted"),),
        # A coordinator's home reads the few answers that do not count each time it opens, and the
        # reminder of reopened fields reads the discarded ones (QA-6, UC-06 V11). Each export and
        # each retry reads the few blanked answers on the core's thread (D-1059).
        partial_indexes=(
            PartialIndex(("not_counted_reason",), '"counted" = 0'),
            PartialIndex(("id",), '"blanked" = 1'),
        ),
    ),
    Addition(
        "answer",
        "UC-10 E18 and D-370: no decision counts an answer that the arrival check refused for its "
        "key, and the verdict carries no reason, so the row keeps the refusal",
        (
            optional(
                "refused_on_arrival",
                "INTEGER",
                "Optional[bool]: whether the arrival check refused its record",
            ),
        ),
    ),
    # Media reads the few marked answers at each record that may change one, among the hundreds of
    # thousands of an organisation (QA-6).
    Addition(
        "answer",
        "D-421 and D-1114: her answer on a sequence says whether the camera was being set up, and "
        "no class diagram keeps the mark",
        (
            optional(
                "marked_camera_setup",
                "INTEGER",
                "Optional[bool]: whether she marked a camera setup, or None for nothing said",
            ),
        ),
        partial_indexes=(PartialIndex(("state",), '"marked_camera_setup" = 1'),),
    ),
    Addition(
        "answer_blanking",
        "D-953, D-370 and D-1091: a coordinator's later version of an answer blanks its text in "
        "the shared folder, versions arrive in any order and the arrival check may refuse one, so "
        "the answer keeps each blanking and every computer derives the mark from them",
        (
            required("id", "TEXT", "RecordId: the record of the version"),
            required("answer", "TEXT", "ObservationId: the answer it blanks"),
            required("author", "TEXT", "PersonId: who wrote the version"),
            flag("counts", "bool: 0 once the arrival check refused it"),
        ),
        indexes=(("answer",),),
    ),
    Addition(
        "answer_marking",
        "D-265, D-580 and D-1091: a later version of an answer may mark its time as "
        "estimated, versions arrive in any order and the arrival check may refuse one, so "
        "the answer keeps each version of its author that marks it and every computer "
        "derives the mark from them",
        (
            required("id", "TEXT", "RecordId: the record of the version"),
            required("answer", "TEXT", "ObservationId: the answer it marks"),
            required("author", "TEXT", "PersonId: who wrote the version"),
            flag("counts", "bool: 0 once the arrival check refused it"),
        ),
        indexes=(("answer",),),
    ),
    Addition(
        "answer_reply_opening",
        "D-717, D-370 and D-1091: a later version of a flagged answer records when its author "
        "opened the experts' reply, her later answers on the sequence count only if they arrive "
        "before that version does, and every computer derives the moment from the versions that "
        "count, so the answer keeps each version, with its arrival once it has one",
        (
            required("id", "TEXT", "RecordId: the record of the version"),
            required("answer", "TEXT", "ObservationId: the flagged answer it opens"),
            required("author", "TEXT", "PersonId: who wrote the version"),
            required("opened_at", "TEXT", "DateTime (D-371): when she opened the reply"),
            optional(
                "arrived_at", "TEXT", "Optional[DateTime]: the arrival stamp; none while it waits"
            ),
            flag("counts", "bool: 0 once the arrival check refused it"),
        ),
        indexes=(("answer",), ("author",)),
    ),
    Addition(
        "answer_view_flank",
        "UC-48 main.2 and D-1114: an answer on an individual marks the flank that each view of "
        "the animal shows, and the next person sees the latest mark that counts, so the answer "
        "keeps one row for each view that she marked",
        (
            required("answer", "TEXT", "ObservationId: the answer that marks the view"),
            required("medium", "TEXT", "MediaId: the view"),
            required("flank", "TEXT", "Flank: the flank that the view shows"),
        ),
        key=("answer", "medium"),
    ),
    Addition(
        "arrived_take",
        "CE-7 and D-1114: a coordinator may count the answers of a take that did not count, which "
        "has no assignment, and only this row then tells whose take it was and of which work",
        (
            required("id", "TEXT", "AssignmentId: the take, counted or refused"),
            required("holder", "TEXT", "PersonId"),
            required("kind", "TEXT", "AssignmentKind: the work of its batch"),
            required(
                "qualified",
                "INTEGER",
                "bool: the holder held a role for that work at the take's arrival or earlier",
            ),
        ),
        key=("id",),
    ),
    Addition(
        "assignment",
        "C52 of D-1079: the completion step reads the open escalations of the author of each "
        "record, so a long replay reads them for every record",
        (),
        indexes=(("holder",),),
    ),
    Addition(
        "assignment_closing",
        _WHOM_TO_TELL,
        (
            optional(
                "fields_left",
                "TEXT",
                "Optional[JSON]: the escalated fields that still waited; none for a batch",
            ),
        ),
    ),
    _counts_on_its_animal("audit_disagreement"),
    Addition(
        "batch",
        _BATCH_LOCK,
        (
            optional(
                "partition_lock",
                "TEXT",
                "Optional[PartitionLockId]: the lock whose acceptance made the batch",
            ),
        ),
    ),
    Addition(
        "batch_act",
        "D-370 and D-1091: a coordinator's act on batches writes several records into "
        "one file, which sort at random, so the first record handled judges the act once "
        "and each other record of it reads that verdict, and a later act reads which "
        "acts counted on its batches, and the coordinator's screen reads what an act did",
        (
            required("id", "TEXT", "ActId: the act that each of its records names"),
            flag("counts", "bool: 1 when the act was the earliest on each batch it names"),
            required("batches", "TEXT", "JSON list of BatchId: the batches the act names"),
            optional("author", "TEXT", "Optional[PersonId]: the coordinator who wrote the act"),
            required("mark", "TEXT", "JSON: the act's mark, which get_batch_change_result reads"),
        ),
    ),
    Addition(
        "batch_membership",
        "D-370 and C52 of D-1079: a membership whose record waits is on its author's computer "
        "alone, so its sequence leaves the batch as complete only once the record arrived, at "
        "the stamp that every computer gives",
        (flag("arrived", "bool: its record arrived; false while it waits"),),
        # The experts' check reads the surveys of one sequence at each judged record (UC-47 V6).
        indexes=(("sequence",),),
    ),
    Addition(
        "behaviour_span",
        "D-370 and D-689: the vote on the spans reads the ones whose record arrived, so that every "
        "computer puts the same spans in force",
        (optional("arrived_at", "TEXT", "Optional[DateTime] (D-371): none while it waits"),),
    ),
    # The match reads the latest box that a person placed on a frame, and no box that still waits.
    Addition(
        "bounding_box",
        _MATCHED_TRACKS,
        (
            optional("drawn_track", "TEXT", "Optional[TrackId]: its record's, once matched"),
            optional("arrived_at", "TEXT", "Optional[DateTime] (D-371): none while it waits"),
        ),
        indexes=(("drawn_track",),),
    ),
    Addition(
        "box_in_force",
        _IN_FORCE,
        (
            required("id", "TEXT", "UUID: derived from the track and the frame"),
            required("sequence", "TEXT", "SequenceId: the animal's sequence"),
            required("track", "TEXT", "TrackId: the track on which the animal's answers count"),
            required("medium", "TEXT", "MediaId: the photo or the clip"),
            optional("instant", "INTEGER", "Optional[Duration]: microseconds into the clip"),
            required("box", "TEXT", "Box"),
        ),
        indexes=(("sequence",),),
    ),
    Addition(
        "calibration",
        "D-1091: a calibration rules from the arrival of its record, and two calibrations may "
        "arrive with one stamp, so the row keeps its record's identifier beside the stamp, and "
        "the judge orders calibrations as it orders answers",
        (required("arrived_record", "TEXT", "RecordId: the record whose arrival it took"),),
    ),
    Addition(
        "catalogue_version",
        _CATALOGUE_VERSIONS,
        (
            required("id", "TEXT", "RecordId: the record of the version"),
            required("entity", "TEXT", "the individual or characteristic it versions"),
            required("number", "INTEGER", "int: 1 for the record that creates it"),
            optional("supersedes", "TEXT", "Optional[RecordId]: the version replaced"),
            required("body", "TEXT", "JSON: the entity as the version gives it"),
            optional("arrived_stamp", "TEXT", "Optional[DateTime] (D-1091): its arrival"),
            required("counts", "INTEGER", "bool: judged once, when the record arrives"),
            required("author", "TEXT", "PersonId: who wrote the record (D-580)"),
        ),
    ),
    Addition(
        "characteristic",
        _CATALOGUE_VERSIONS,
        (required("record", "TEXT", "RecordId: the record of the version shown"),),
    ),
    Addition(
        "closed_guide",
        _UNSAVED_WORK,
        (required("person", "TEXT", "PersonId: who skipped or finished the guide"),),
        key=("person",),
    ),
    # Records of one file share a stamp, so the draw needs a version's record too to
    # tell whether the version had arrived before an answer of the same file (D-1091).
    Addition(
        "consensus_rule",
        "D-1091 and D-1095: the draw reads the version in force at an arrival",
        (required("arrived_record", "TEXT", "RecordId: the record of its arrival"),),
    ),
    # A discard that waits keeps no row, so every row has its arrival.
    Addition(
        "discard",
        "D-184 and D-1091: an answer counted until the discard arrived, and an expert's correction "
        "is compared with what was Final when it arrived",
        (required("arrived_stamp", "TEXT", "DateTime (D-1091): its arrival"),),
    ),
    # The author's computer handles her escalation while its record waits, so that she holds
    # nothing she handed on. A state that derives from what arrived reads only the escalations
    # that arrived and counted, and every computer then ends with the same rows (C52 of D-1079).
    Addition(
        "drawing_weight",
        "A239 and D-709: a drawing weight is the association class of a calibration and a "
        "weighed person, so its row names both",
        (
            required("calibration", "TEXT", "CalibrationId: the calibration that weighs her"),
            required("person", "TEXT", "PersonId: the weighed person"),
        ),
        indexes=(("calibration",),),
    ),
    Addition(
        "escalation",
        "C52 of D-1079 and D-1091: a field leaves an escalation, for the state of that "
        "escalation, only when the later escalation that took it has arrived and counted",
        (flag("arrived", "bool: its record arrived and counted; false while it waits"),),
    ),
    Addition(
        "escalation",
        _WHOM_TO_TELL,
        (
            optional(
                "settled_by",
                "TEXT",
                "Optional[RecordId]: the record that left it nothing to answer (UC-19 E7)",
            ),
        ),
        indexes=(("settled_by",),),
    ),
    _counts_on_its_animal("escalation_escalated_fields"),
    # An organisation starts one experts' check at most at each arrival stamp, which the records of
    # one file share. The file keeps what each check served, whom it asked and what it drew, so a
    # later record of the file can replace the check, and the same record handed again starts none
    # (UC-47 V6, C52 of D-1079).
    Addition(
        "experts_check",
        _EXPERTS_CHECK,
        (
            required("id", "TEXT", "the check, the same on every computer"),
            required("organisation", "TEXT", "OrganisationId"),
            flag("whole", "bool: it draws from the organisation, not from its surveys alone"),
            required("surveys", "TEXT", "JSON list of SurveyId: the campaigns that it served"),
            required("started_at", "TEXT", "DateTime (D-371): the arrival that started it"),
            required("started_record", "TEXT", "RecordId: the last record that set the check"),
            required("experts", "TEXT", "JSON list of PersonId: the experts taking part"),
            required("sequences", "TEXT", "JSON list of SequenceId: the sequences drawn"),
        ),
        indexes=(("organisation",),),
    ),
    # An expert joined or left while fewer Final sequences existed than the setting asks, so the
    # check waits until they exist (UC-47 V6.1).
    Addition(
        "experts_check_waiting",
        _EXPERTS_CHECK,
        (required("organisation", "TEXT", "OrganisationId: its next check waits"),),
        key=("organisation",),
    ),
    # The draw of the random check and the blank sweep reads when each field of a
    # sequence last became Final and whether it is Final as blank (D-1085, D-1095).
    Addition(
        "field_of_a_sequence",
        "D-1085 and D-1095: the draw reads the arrival that made a sequence's last field Final",
        (
            optional("final_stamp", "TEXT", "Optional[DateTime]: when it last became Final"),
            optional("final_record", "TEXT", "Optional[RecordId]: that arrival's record"),
            Column(
                "final_blank",
                "INTEGER",
                nullable=True,
                note="Optional[bool]: Final as blank",
                flag=True,
            ),
        ),
        indexes=(("sequence",),),
    ),
    Addition(
        "field_of_a_sequence",
        _AHEAD,
        (optional("number_ahead", "REAL", "Optional[float]: its number ahead, not Final"),),
    ),
    # The work of an annotation batch leaves such a field out, and a query cannot repeat the vote.
    Addition(
        "field_of_a_sequence",
        "D-943 and D-1114: a field that an expert's answer took out of Final waits for the other "
        "experts and asks no annotator",
        (
            Column(
                "reopened_by_expert",
                "INTEGER",
                nullable=True,
                note="Optional[bool]: an expert's answer took it out of Final",
                flag=True,
            ),
        ),
    ),
    # The author's computer shows the field while its record waits, and no other computer has it.
    # The experts' check, the draw of the random check and the state of a batch's sequences
    # therefore read a field only from its arrival (UC-47 V6, D-1085, C52 of D-1079).
    Addition(
        "field_of_a_sequence",
        _EXPERTS_CHECK,
        (optional("arrived_at", "TEXT", "Optional[DateTime] (D-371): none while it waits"),),
    ),
    Addition(
        "field_of_a_sequence",
        "D-370 and D-1114: a refused record creates no field, so the next answer to the field "
        "writes its record again",
        (flag("refused", "bool: a record of it was refused, or a match made it or its arrival"),),
    ),
    # The match makes a field on the track that stays when no record made it there, and gives it
    # an arrival. The first mark tells that arrival from one of the field's own record, so the field
    # loses it when the tracks part. The second mark names a row that the match made for a record
    # that waits. No other computer has that row, and it goes when the tracks part.
    Addition(
        "field_of_a_sequence",
        _MATCHED_TRACKS,
        (
            optional("arrived_by_match", "INTEGER", "Optional[bool]: a match gave its arrival"),
            optional("made_here", "INTEGER", "Optional[bool]: a match made it here alone"),
        ),
    ),
    Addition(
        "field_of_a_sequence_final_ranks",
        "D-293 and D-702: every rank of a species field becomes Final on its own, so the ranks "
        "that are Final lie beside the field's state, and a query names the genus while the "
        "species is still Open. The values of the settled rank stay in "
        "field_of_a_sequence_final_values, whose readers take one species for each field",
        (
            required("field_of_a_sequence", "TEXT", "FieldOfASequenceId: a species field"),
            required("rank", "TEXT", "TaxonRank: a rank that is Final"),
            required("taxon", "TEXT", "Taxon (consensus.taxa): the taxon agreed at the rank"),
            optional("field_value", "TEXT", "Optional[FieldValueId]: the list's value of it"),
        ),
        key=("field_of_a_sequence", "rank"),
    ),
    Addition(
        "field_of_a_sequence_final_values",
        "the planner's ruling of 26 November 2026 under D-1114: the values that each "
        "Final field took (A84) lie beside its state, so a query or another module's view "
        "reads them without running the consensus rule again (D-1046)",
        (
            required("field_of_a_sequence", "TEXT", "A84: FieldOfASequence, Final"),
            required("field_value", "TEXT", "A84: FieldValue, a value it reached"),
        ),
        key=("field_of_a_sequence", "field_value"),
    ),
    Addition(
        "field_of_a_sequence_values_ahead",
        _AHEAD,
        (
            required("field_of_a_sequence", "TEXT", "FieldOfASequenceId: not Final"),
            required("field_value", "TEXT", "FieldValueId: a value its vote puts ahead"),
        ),
        key=("field_of_a_sequence", "field_value"),
    ),
    # The report of an exchange lists the fields that it changed on this computer. The rows follow
    # the order in which this computer received the files, and the record files keep only the order
    # of the stamps, so a replay leaves the rows (pacha.annotation.exchange_notes).
    Addition(
        "field_state_change",
        "the arbiter's ruling of issue 1141 under D-1114: the report of an exchange lists each "
        "field whose state differs before and after it (UC-10 main.2)",
        (
            required("sequence", "TEXT", "SequenceId"),
            required("field", "TEXT", "ObservationFieldId: over every animal of the sequence"),
            required("exchange", "TEXT", "the exchange whose records changed it"),
            required("started_at", "TEXT", "DateTime (D-371): when that exchange began"),
            required("state_before", "TEXT", "FieldState: before the exchange"),
            required("state_after", "TEXT", "FieldState: after its last record so far"),
            required("arrived_at", "TEXT", "DateTime (D-1091): the arrival of that record"),
            required("record", "TEXT", "RecordId: that record, which breaks a tie of stamps"),
        ),
        key=("sequence", "field", "exchange"),
        indexes=(("exchange",),),
    ),
    Addition(
        "field_value",
        "the planner's ruling of 18 November 2026 under D-1114: UC-43 shows a field's "
        "values in order, and the agreement on the life stage reads that order (D-793)",
        (required("position", "INTEGER", "int: its place in its field's list, from 0"),),
    ),
    Addition(
        "field_version",
        _FIELD_VERSIONS,
        (
            required("id", "TEXT", "RecordId: the record of the version"),
            required("entity", "TEXT", "the field, value or setting it versions"),
            required("record_type", "TEXT", "the record's type: its kind of entity"),
            required("number", "INTEGER", "int: 1 for the record that creates it"),
            optional("supersedes", "TEXT", "Optional[RecordId]: the version replaced"),
            required("author", "TEXT", "PersonId: who signed the version (D-932)"),
            required("body", "TEXT", "JSON: the entity as the version gives it"),
            optional("arrived_stamp", "TEXT", "Optional[DateTime] (D-1091): its arrival"),
            required("counts", "INTEGER", "bool: judged once, when the record arrives"),
        ),
        indexes=(("entity",),),
    ),
    # Each arriving answer may start an experts' check, and QA-8 leaves it 36 ms, so the file keeps
    # which sequences are Final and in which surveys, and a count reads no field again.
    Addition(
        "final_sequence",
        _FINAL_SEQUENCES,
        (
            required("sequence", "TEXT", "SequenceId: the sequence is complete"),
            required("organisation", "TEXT", "OrganisationId"),
        ),
        key=("sequence",),
        indexes=(("organisation",),),
    ),
    Addition(
        "final_sequence_surveys",
        _FINAL_SEQUENCES,
        (
            required("survey", "TEXT", "SurveyId: an annotation batch of it held the sequence"),
            required("sequence", "TEXT", "SequenceId: the sequence is complete"),
        ),
        key=("survey", "sequence"),
        indexes=(("sequence",),),
    ),
    Addition(
        "freeing",
        "D-1091: an assignment's notice tells only a freeing that arrived after the assignment was "
        "issued, and a freeing that completed it did so at this stamp (UC-02 E10)",
        (required("arrived_stamp", "TEXT", "DateTime (D-1091): its arrival"),),
    ),
    _counts_on_its_animal("give_back"),
    Addition(
        "hand_back",
        _BATCH_HOLD,
        (required("arrived_at", "TEXT", "DateTime (D-1091): its arrival"),),
    ),
    Addition(
        "held_field",
        "D-941: a field that its holder passed to nobody is never offered to her again, and a "
        "holding's end does not otherwise say who ended it",
        (optional("passed_by", "TEXT", "Optional[PersonId]: who passed the field on"),),
    ),
    _counts_on_its_animal("held_field"),
    Addition(
        "individual",
        _CATALOGUE_VERSIONS,
        (
            required("version", "INTEGER", "int: the number of the version shown"),
            required("record", "TEXT", "RecordId: the record of the version shown"),
        ),
    ),
    Addition(
        "last_batch_size",
        _UNSAVED_WORK,
        (
            required("coordinator", "TEXT", "PersonId"),
            required("kind", "TEXT", "BatchKind"),
            required("size", "INTEGER", "int: the size of her last accepted request"),
        ),
        key=("coordinator", "kind"),
    ),
    Addition(
        "late_answer_decision",
        "CE-7 and D-370: a coordinator's decision counts the late answers that it names, and it "
        "may arrive before one of them, so each named answer waits here for its own record",
        (
            required("record", "TEXT", "RecordId: the decision to count"),
            required("answer", "TEXT", "ObservationId: an answer that it names"),
        ),
        key=("record", "answer"),
    ),
    Addition(
        "medium_file_state",
        _MEDIA_FACTS,
        (
            required("record", "TEXT", "RecordId: one counted CardMedium record"),
            required("medium", "TEXT", "MediaId: the medium that the record gives"),
            required("sequence", "TEXT", "SequenceId: its sequence by that record"),
            required("file_state", "TEXT", "FileState: its file by that record"),
            required("recorded_at", "TEXT", "DateTime (D-371): the record's time"),
            # A record may only copy an older state of the file, so the time of the change, and
            # not that of the record, places the change among the others (UC-16 E10). A record
            # that only repeats a state changes nothing, so it has no such time (GF9 in
            # docs/design/media.md).
            optional("changed_at", "TEXT", "Optional[DateTime] (D-371): what places the change"),
            optional("act", "TEXT", "Optional[NamedAct]: the act that names itself"),
            flag("is_import", "bool: an import brought the file"),
        ),
        key=("record",),
        indexes=(("medium",), ("sequence",)),
    ),
    Addition(
        "message",
        "D-370 and D-1091: a message that arrives after its author's right ended stays in the "
        "history, marked not counted, and out of the conversation until a coordinator counts it, "
        "so the row keeps the verdict that the arrival check gave",
        (flag("counted", "bool: 0 once the arrival check refused it"),),
    ),
    # A message written without a connection waits in the outbox, and its author's screen says
    # «por enviar» until it arrives (UC-45 E2).
    Addition(
        "message",
        "D-370 and D-1091: the row of a message keeps whether its record arrived, so the "
        "conversation says which messages still wait to be sent (UC-45 E2)",
        (optional("arrived", "INTEGER", "Optional[bool]: 1 once its record arrived"),),
    ),
    _counts_on_its_animal("message"),
    # A new version of the rule votes the boxes of every sequence again, and QA-8 leaves each one
    # 36 ms. The vote therefore finds the answers and the tracks of a sequence by an index.
    _counts_on_its_animal("observation", ("sequence",)),
    # The draw of the experts' check hashes the arrival stamp of the record that set the check, and
    # each settings record carries the whole check, so the row keeps which record changed it last
    # (UC-47 V6, D-1114).
    Addition(
        "organisation_settings",
        _EXPERTS_CHECK,
        (
            required("experts_check", "TEXT", "JSON: when the check runs and who takes part"),
            optional("check_arrived_at", "TEXT", "Optional[DateTime]: when that check arrived"),
            optional("check_arrived_record", "TEXT", "Optional[RecordId]: the record that set it"),
        ),
    ),
    Addition(
        "reference_photo",
        _CATALOGUE_VERSIONS,
        (required("record", "TEXT", "RecordId: the photo's last record"),),
    ),
    Addition(
        "reference_photo_change",
        _CATALOGUE_VERSIONS,
        (
            required("id", "TEXT", "RecordId: the photo's record or its removal"),
            required("photo", "TEXT", "ReferencePhotoId: the photo it changes"),
            required("act", "TEXT", "RecordId: the individual's version of the act"),
            required("change", "TEXT", "PhotoChange: added, best or removed"),
            required("body", "TEXT", "JSON: the photo as the change leaves it"),
        ),
    ),
    # The draw leaves out the rows of a track that a counted removal ended, and only from
    # the removal's arrival, so every computer draws the sequence at that arrival
    # (D-1085, D-1091).
    Addition(
        "removal_record",
        "D-1085 and D-1091: the draw reads when a removal ended a drawn track",
        (
            optional(
                "arrived_at",
                "TEXT",
                "Optional[DateTime]: when a counted removal of a track arrived",
            ),
        ),
        indexes=(("removed",),),
    ),
    # A read of tracks leaves out the tracks that this table names, so the tracks that joined an
    # animal stand here too. A read that keeps the fields of an ended track leaves out the joined
    # ones with joined_no_other of pacha.annotation.sequence_fields.
    Addition(
        "removal_record",
        _MATCHED_TRACKS,
        (optional("counts_on", "TEXT", "Optional[TrackId]: where a matched track counts"),),
        indexes=(("counts_on",),),
    ),
    Addition(
        "reopened_field",
        _WHOM_TO_TELL,
        (
            required("record", "TEXT", "RecordId: the record that took the field out of Final"),
            required("field_of_a_sequence", "TEXT", "FieldOfASequenceId"),
            required(
                "authors", "TEXT", "JSON: each PersonId whose answer still counts after the record"
            ),
        ),
        key=("record", "field_of_a_sequence"),
    ),
    Addition(
        "review_batch",
        _EXPERTS_CHECK,
        (optional("checked_by", "TEXT", "Optional[PersonId]: the expert of an experts' check"),),
    ),
    # A drawn field keeps its entry while it stays Final, so a later draw of its sequence
    # compares the field's last Final arrival with the earlier draw's, record included,
    # since records of one file share a stamp (D-731, D-1091).
    Addition(
        "review_queue_entry",
        "D-731 and D-1091: a later draw reads the arrival of an earlier draw's entry",
        (optional("entered_queue_record", "TEXT", "Optional[RecordId]: that arrival's record"),),
    ),
    # A later draw replaces the entry of a field that left Final since its earlier draw, and the
    # experts' blind answers checked what the rule had decided at the first one.
    Addition(
        "review_queue_entry",
        "UC-47 V2 and D-740: the validation report decides a drawn field as it stood at the first "
        "draw that took it",
        (
            optional("first_drawn_at", "TEXT", "Optional[DateTime]: when a draw first took it"),
            optional("first_drawn_record", "TEXT", "Optional[RecordId]: that arrival's record"),
        ),
    ),
    # An expert's doubt of a model's label writes the same record as her doubt of a field, and its
    # field stays with the annotators. The mark of a doubt that ended is 0 too, so the entry needs a
    # sign of its own.
    Addition(
        "review_queue_entry",
        "D-943 and UC-21 V16.2: the doubt of a model's label never waits for an expert",
        (optional("model_label", "TEXT", "Optional[PredictionId]: the label an expert doubted"),),
    ),
    _counts_on_its_animal("review_queue_entry"),
    Addition(
        "sequence_repair",
        _MEDIA_FACTS,
        (
            required("sequence", "TEXT", "SequenceId"),
            flag("in_repair", "bool: it waits for a medium now"),
            optional(
                "returned_at",
                "TEXT",
                "Optional[DateTime] (D-371): the record that ended its last repair",
            ),
        ),
        key=("sequence",),
    ),
    Addition(
        "sequence_withdrawal",
        _MEDIA_FACTS,
        (
            required("sequence", "TEXT", "SequenceId"),
            required("withdrawn_at", "TEXT", "DateTime (D-371): the record's time"),
            required("record", "TEXT", "RecordId: the first record that withdrew it"),
        ),
        key=("sequence",),
    ),
    Addition(
        "shown_field",
        _SHOWN,
        (
            required(
                "field_of_a_sequence", "TEXT", "A91: FieldOfASequence, whose answers she showed"
            ),
            required("person", "TEXT", "A91: PersonId, the coordinator who showed them"),
            required("sequence", "TEXT", "SequenceId: the field's sequence"),
            flag("closes_answers", "bool: she showed the whole sequence, so her answers close"),
            optional("arrived_at", "TEXT", "Optional[DateTime] (D-371): none while it waits"),
        ),
        indexes=(("field_of_a_sequence",), ("sequence", "person")),
    ),
    _counts_on_its_animal("shown_field"),
    Addition(
        "span_in_force",
        _IN_FORCE,
        (
            required("id", "TEXT", "UUID: derived from the track, the behaviour and the span"),
            required("sequence", "TEXT", "SequenceId: the animal's sequence"),
            required("track", "TEXT", "TrackId: the track on which the animal's answers count"),
            required("value", "TEXT", "FieldValueId: the behaviour"),
            required("span", "TEXT", "Interval[DateTime]"),
        ),
        indexes=(("sequence",),),
    ),
    Addition(
        "species_in_group",
        "the arbiter's ruling of 22 December 2026 under D-1114: a version of the rule places the "
        "species in its groups, and the vote reads the groups of each version, so a later version "
        "moves no field's Final arrival (D-1095). species.group follows the version in force",
        (
            required("consensus_rule", "TEXT", "A207: ConsensusRule, the version"),
            required("species", "TEXT", "A67: Species, in one group of the version at most"),
            required("species_group", "TEXT", "A67: SpeciesGroup"),
        ),
        key=("consensus_rule", "species"),
    ),
    Addition(
        "species_taxonomic_group",
        "A196 gives a species one taxonomic group for each rank, and an answer counts at every "
        "rank above its own (D-293). species.taxonomic_group keeps only the finest of them",
        (
            required("species", "TEXT", "A196: Species, a value of the species list"),
            required("rank", "TEXT", "TaxonRank: family, order or class"),
            required("taxonomic_group", "TEXT", "A196: TaxonomicGroup of that rank"),
        ),
        key=("species", "rank"),
    ),
    Addition(
        "track",
        _MATCHED_TRACKS,
        (optional("arrived_at", "TEXT", "Optional[DateTime] (D-371): none while it waits"),),
        indexes=(("sequence",),),
    ),
    Addition(
        "uncounted_calibration",
        "UC-47 E2, V5.1 and D-710: a calibration that lost at its arrival stays in the history "
        "marked not counted, so list_calibrations names it, while the vote and the return read "
        "only the calibrations that counted",
        (
            required("id", "TEXT", "CalibrationId: the calibration that does not count"),
            required("organisation", "TEXT", "OrganisationId: the organisation it calibrates"),
            required("accepted_by", "TEXT", "PersonId: the coordinator who signed it"),
            required("arrived_at", "TEXT", "DateTime (D-371): its arrival stamp"),
            required("arrived_record", "TEXT", "RecordId: the record whose arrival it took"),
        ),
        indexes=(("organisation",),),
    ),
    Addition(
        "unsaved_answer",
        _UNSAVED_WORK,
        (
            required("annotator", "TEXT", "PersonId: whose work it is"),
            required("sequence", "TEXT", "SequenceId: the sequence set aside or left open"),
            required("answer", "TEXT", "JSON: her SequenceAnswer so far"),
            required("place", "INTEGER", "int: the order in which the work was kept, from 1"),
            # The next session opens first the sequence that she left open, and a sequence set
            # aside waits for the end of the batch, so the row tells the two apart (UC-02 E2, V11).
            # The assignment keeps the work out of a later one on the same batch (UC-02 E4).
            optional(
                "left_open_in",
                "TEXT",
                "AssignmentId: where she left it open; none once she set it aside",
            ),
            optional(
                "left_open_at",
                "TEXT",
                "DateTime: her last change while it was open; none once she set it aside",
            ),
        ),
        key=("annotator", "sequence"),
    ),
    Addition(
        "unsaved_field_work",
        _UNSAVED_WORK,
        (
            required("member", "TEXT", "PersonId: whose work it is"),
            required(
                "field_of_a_sequence",
                "TEXT",
                "FieldOfASequenceId: the field set aside or left open",
            ),
            required("work", "TEXT", "JSON: her UnsavedWork so far"),
            required("place", "INTEGER", "int: the order in which the work was kept, from 1"),
            # The next session opens first the field that she left open, and a field set aside
            # waits for the end of the batch, so the row tells the two apart (UC-16 E3, V5). The
            # assignment tells whether the work still counts: a closing loses it (UC-16 E8).
            optional(
                "left_open_in",
                "TEXT",
                "AssignmentId: where she left it open; none once she set it aside",
            ),
            optional(
                "left_open_at",
                "TEXT",
                "DateTime: her last change while it was open; none once she set it aside",
            ),
        ),
        key=("member", "field_of_a_sequence"),
    ),
)
