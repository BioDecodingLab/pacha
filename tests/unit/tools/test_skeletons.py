"""Tests of the rules by which tools/skeletons turns the design files into code."""

import hashlib
import json
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.silenced_checks import find_silencings
from tools.skeletons import classes, goals, output, prose
from tools.skeletons.classes import ClassTable, reads_as_note
from tools.skeletons.design import (
    Method,
    ModelDecision,
    ModelEnumeration,
    added_values,
    left_out,
    merged_values,
    read_glossary,
)
from tools.skeletons.goals import GoalTable, Statement, without_actor, words_of
from tools.skeletons.kernel import (
    enumeration_summary,
    member_line,
    member_name,
    value_decisions,
)
from tools.skeletons.members import Form, Signature, kinds_text, method_signature, render_method
from tools.skeletons.modules import users_sentence
from tools.skeletons.prose import Doc, SummaryTable, cited, clean, listed, names_someone, spaced
from tools.skeletons.source import SourceFile, Symbol
from tools.skeletons.types import UNION, TypeExpr, normalise, parse_type, render

_NAMES = st.sampled_from(["PersonId", "MediaId", "Answer", "int", "str", "datetime"])


def _plain(name: str) -> str:
    return name


def _hashed(word: str) -> str:
    return hashlib.sha256(word.encode()).hexdigest()[:24]


def _types(depth: int) -> st.SearchStrategy[TypeExpr]:
    leaf = _NAMES.map(TypeExpr)
    if depth == 0:
        return leaf
    inner = _types(depth - 1)
    return st.one_of(
        leaf,
        st.builds(lambda arg: TypeExpr("list", (arg,)), inner),
        st.builds(lambda arg: TypeExpr("set", (arg,)), inner),
        st.builds(lambda key, value: TypeExpr("dict", (key, value)), leaf, inner),
    )


@given(_types(3))
def test_a_written_type_reads_back_as_the_same_tree(expr: TypeExpr) -> None:
    assert parse_type(render(expr, _plain)) == expr


@pytest.mark.parametrize(
    ("design", "code"),
    [
        ("Optional[MediaId]", "MediaId | None"),
        ("Optional[Optional[MediaId] | str]", "MediaId | str | None"),
        ("DateTime", "datetime"),
        ("Interval[Date]", "Interval[date]"),
        ("Interval", "Interval[datetime]"),
        ("tuple", "tuple[object, ...]"),
        ("dict[str, object]", "dict[str, object]"),
    ],
)
def test_a_design_type_becomes_its_python_annotation(design: str, code: str) -> None:
    assert render(normalise(parse_type(design), frozen=False), _plain) == code


def test_a_frozen_value_holds_a_tuple_for_a_list_and_a_frozenset_for_a_set() -> None:
    expr = normalise(parse_type("Optional[list[set[MediaId]]]"), frozen=True)

    assert render(expr, _plain) == "tuple[frozenset[MediaId], ...] | None"


def test_a_type_with_a_missing_bracket_is_refused() -> None:
    with pytest.raises(ValueError, match="ends too early"):
        parse_type("list[MediaId")


def test_a_union_keeps_one_of_each_option_and_puts_none_last() -> None:
    expr = normalise(parse_type("Optional[MediaId] | MediaId | str"), frozen=False)

    assert expr == TypeExpr(UNION, (TypeExpr("MediaId"), TypeExpr("str"), TypeExpr("None")))


def test_a_first_sentence_that_fits_becomes_the_summary() -> None:
    table = SummaryTable(pairs={})

    summary, rest = table.split("Cancels a task. PACHA keeps its finished units.", 40)

    assert (summary, rest) == ("Cancels a task.", "PACHA keeps its finished units.")


def test_a_long_sentence_takes_the_summary_and_rest_of_its_pair_and_states_each_once() -> None:
    text = "Creates the acceptance of the model, with the threshold that the expert kept."
    table = SummaryTable(
        pairs={text: ("Creates the acceptance.", "The acceptance holds the threshold.")},
    )

    summary, rest = table.split(f"{text} PACHA signs it.", 40)

    assert (summary, rest) == (
        "Creates the acceptance.",
        "The acceptance holds the threshold. PACHA signs it.",
    )
    assert table.used == {text}


def test_a_long_sentence_without_a_pair_or_a_safe_split_is_reported_missing() -> None:
    text = "Creates the acceptance of the model, with the threshold that the expert kept."
    table = SummaryTable(pairs={})

    table.split(text, 40)

    assert table.missing == {text: 40}


@pytest.mark.parametrize(
    ("text", "summary", "rest"),
    [
        (
            "Removes every track of the sequence; the proposals stay recorded.",
            "Removes every track of the sequence.",
            "The proposals stay recorded.",
        ),
        (
            "The batch has nothing left for this person (UC-01 E2).",
            "The batch has nothing left for this person.",
            "Sources: UC-01 E2.",
        ),
        (
            "A mark that helps tell individuals apart, such as a torn ear edge.",
            "A mark that helps tell individuals apart.",
            "Example: a torn ear edge.",
        ),
    ],
)
def test_a_long_sentence_splits_at_a_semicolon_a_final_citation_or_a_final_example(
    text: str,
    summary: str,
    rest: str,
) -> None:
    table = SummaryTable(pairs={})

    assert table.split(text, 45) == (summary, rest)
    assert not table.missing


@pytest.mark.parametrize(
    "text",
    [
        (
            "Creates the assignment of the batch for the person who takes it; she issues it to "
            "herself."
        ),
        "Deletes a camera and keeps its record for restoring; deployments that name it keep it.",
    ],
)
def test_a_clause_that_opens_with_or_holds_a_pronoun_never_splits_by_itself(text: str) -> None:
    table = SummaryTable(pairs={})

    table.split(text, 70)

    assert table.missing == {text: 70}


_PRONOUNS = {"he", "her", "hers", "him", "his", "it", "its", "she", "their", "them", "they"}


def _opening_word(text: str) -> str:
    return text.split(" ", 1)[0].lower()


def test_no_rest_of_the_summaries_file_opens_with_a_pronoun_or_repeats_its_summary() -> None:
    pairs = json.loads(prose.SUMMARIES.read_text(encoding="utf-8"))

    openers = [rest for _, rest in pairs.values() if _opening_word(rest) in _PRONOUNS]
    repeats = [summary for summary, rest in pairs.values() if summary == rest]

    assert openers == []
    assert repeats == []


def test_no_text_of_the_goals_file_opens_with_a_pronoun() -> None:
    texts = json.loads(goals.GOALS.read_text(encoding="utf-8"))

    assert [text for text in texts.values() if _opening_word(text) in _PRONOUNS] == []


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("The review notice.", "ReviewNotice"),
        ("Spare key (S10); D-1004.", "SpareKey"),
        ("The job sheet (D-1058).", "JobSheet"),
        ("s13.3.4 (a service with one instance); named in a contract.", "LocalSettings"),
        ("D-954; contract of reject_key_registration Q1.", "RegistrationRejection"),
        ("BC6 keeps its kept views as records (D-1050).", "NamedView"),
        ("relation BC2-BC6: package and licence records; D-265.", "LicenceRecord"),
        ("Queue of heavy tasks (S12); D-1059; one instance (s13.3.4).", "HardwareQueue"),
        ("The last import of a field (contexts.json).", "ValueImport"),
    ],
)
def test_a_note_restates_the_name_holds_codes_opens_with_or_cites_a_code_or_names_a_design_file(
    text: str,
    name: str,
) -> None:
    assert reads_as_note(text, name)


def test_a_text_that_says_what_the_class_is_reads_as_no_note() -> None:
    text = "The record that a calibration awaits (D-265 (every act is a record); UC-47 V1.2)."

    assert not reads_as_note(text, "CalibrationPrepared")


def test_a_class_takes_its_written_text_keeps_a_description_and_reports_a_note() -> None:
    table = ClassTable(texts={"SpareKey": "A coordinator's spare key."})

    texts = [
        table.text_of("SpareKey", "Spare key (S10); D-1004."),
        table.text_of("Notice", "A notice for one person."),
        table.text_of("LateActGroup", "Late act group (S13); D-370."),
    ]

    assert texts == [
        "A coordinator's spare key.",
        "A notice for one person.",
        "Late act group (S13); D-370.",
    ]
    assert table.used == {"SpareKey"}
    assert table.missing == {"LateActGroup"}


def test_no_class_text_reads_as_a_note_opens_with_a_pronoun_or_names_someone() -> None:
    texts = json.loads(classes.CLASSES.read_text(encoding="utf-8"))

    assert [
        name
        for name, text in texts.items()
        if reads_as_note(text, name) or _opening_word(text) in _PRONOUNS or names_someone(text)
    ] == []


def test_a_station_code_of_the_real_data_becomes_an_invented_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(prose, "_STATION_PREFIXES", frozenset({_hashed("qqz")}))

    assert clean("such as QQZ03_R1 for station QQZ03") == "such as ST03_R1 for station ST03"


def test_a_datum_such_as_wgs84_keeps_its_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prose, "_STATION_PREFIXES", frozenset({_hashed("qqz")}))

    assert clean("A point on Earth in WGS84 decimal degrees.") == (
        "A point on Earth in WGS84 decimal degrees."
    )


def test_a_camera_label_with_or_without_spaces_becomes_cam_with_its_number(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(prose, "_FORBIDDEN", frozenset({_hashed("zq")}))

    assert clean("Such as «ZQ205» for ZQ 205, ZQ CT 22 or ZQCT22.") == (
        "Such as «CAM205» for CAM 205, CAM CT 22 or CAMCT22."
    )


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        (
            (
                "A backup run is kept for the place. It is a design item of strike S15, so its "
                "model_ref is the place (UC-15 main.4)."
            ),
            "A backup run is kept for the place (UC-15 main.4).",
        ),
        (
            (
                "The password stays in the folder (UC-15 V8.4). It is a design item of strike S15, "
                "so its model_ref is the organisation (D-371)."
            ),
            "The password stays in the folder (UC-15 V8.4; D-371).",
        ),
        (
            (
                "The lock names her as its holder; the lock is a design item of strike S12, so it "
                "names no concept of model.json and its model_ref is the membership it guards."
            ),
            "The lock names her as its holder.",
        ),
        (
            (
                "The transfer runs again. It is a design item of strike S12, so its model_ref is "
                "the media it carries; model.json has no concept for a photo transfer (UC-50 V5.2)."
            ),
            "The transfer runs again (UC-50 V5.2).",
        ),
        (
            (
                "The medium shows its state (UC-41 main.4; D-969). The fact belongs to the local "
                "store, so the contract names the DTO field status and the notes list the gap."
            ),
            "The medium shows its state (UC-41 main.4; D-969).",
        ),
        (
            (
                "Keeps the location on the computers that reach it. model.json has no attribute "
                "for it, so the contract lists it here until the model carries it."
            ),
            "Keeps the location on the computers that reach it.",
        ),
    ],
)
def test_a_clause_about_the_design_files_leaves_and_its_citation_joins_the_clause_before(
    text: str,
    plain: str,
) -> None:
    assert clean(text) == plain


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        ("her unread notices (design item of S13)", "her unread notices (strike S13)"),
        ("the notice (design item of S13; D-488)", "the notice (strike S13; D-488)"),
        (
            "k.computer (the ComputerKey design item of S10)",
            "k.computer (the ComputerKey of strike S10)",
        ),
        ("her ComputerKey design items of S10, each", "her ComputerKey items of strike S10, each"),
        (
            "false: no element of model.json keeps the camera-setup mark (UC-02 V8.2)",
            "false: the conceptual model keeps no camera-setup mark (UC-02 V8.2)",
        ),
        (
            "the line; no attribute of model.json holds it",
            "the line; no attribute of the conceptual model holds it",
        ),
        (
            "interface data (ops_catalog.json gaps, UC-02 V18.1)",
            "interface data (operations catalog, UC-02 V18.1)",
        ),
        ("computed (gaps, UC-09 main.1)", "computed (operations catalog, UC-09 main.1)"),
        (
            "UC-32 V2, ops_catalog.json cancel_evaluation",
            "UC-32 V2, the catalog's cancel_evaluation",
        ),
        ("a layer of contexts.json (D-363)", "a layer of the context map (D-363)"),
        (
            "the sequences that no open batch holds, computed (catalog gap, verdict computed)",
            "the sequences that no open batch holds, computed",
        ),
        (
            "her last answer (C8.lastAnswerAt, derived; catalog gap, verdict in model)",
            "her last answer (C8.lastAnswerAt, derived)",
        ),
        (
            "storage data outside the model (catalog gap, verdict technology)",
            "storage data outside the conceptual model",
        ),
        (
            "the triggers saved (no element of the model; see the open points)",
            "the triggers saved (no element of the conceptual model)",
        ),
        (
            (
                "The model holds no notice, so the contract names the concept Person and the "
                "Desktop shell keeps the notice (s12.6.11, p. 240)."
            ),
            (
                "The Desktop shell keeps the notice, which the conceptual model leaves out "
                "(Object-Oriented Analysis and Design for Information Systems, §12.6.11, p. 240)."
            ),
        ),
    ],
)
def test_a_strike_a_model_attribute_and_a_design_file_take_the_words_of_the_docs(
    text: str,
    plain: str,
) -> None:
    assert clean(text) == plain


def test_a_line_naming_a_design_item_model_ref_design_file_or_catalog_gap_is_named() -> None:
    files = [
        ("a.py", '"""Holds the place (strike S15)."""\nvalue = json.dumps(place)\n'),
        ("b.py", "# a design item of S12\n# its model_ref\n# see model.json\n# a catalog gap\n"),
    ]

    assert prose.design_terms_in(files) == [
        "b.py:1: # a design item of S12",
        "b.py:2: # its model_ref",
        "b.py:3: # see model.json",
        "b.py:4: # a catalog gap",
    ]


@pytest.mark.parametrize(
    ("sources", "text"),
    [
        (
            ["UC-02 V18.1", "ops_catalog.json gaps, UC-02 V18.1"],
            "The window keeps it (UC-02 V18.1, operations catalog).",
        ),
        (["D-623", "D-623"], "The window keeps it (D-623)."),
        (
            ["UC-12 Create, step 2", "UC-12 Update, step 2"],
            "The window keeps it (UC-12 Create, step 2, UC-12 Update, step 2).",
        ),
    ],
)
def test_a_bracket_of_sources_holds_each_code_once_and_keeps_a_comma_inside_a_code(
    sources: list[str],
    text: str,
) -> None:
    assert cited("The window keeps it", sources) == text


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        (
            "The code is never given again (s12.6.3, p. 232).",
            (
                "The code is never given again (Object-Oriented Analysis and Design for "
                "Information Systems, §12.6.3, p. 232)."
            ),
        ),
        (
            "The name is unique (C39, s12.7.1).",
            (
                "The name is unique (C39, Object-Oriented Analysis and Design for Information "
                "Systems, §12.7.1)."
            ),
        ),
    ],
)
def test_a_section_of_the_book_names_the_book_and_takes_the_section_sign(
    text: str,
    plain: str,
) -> None:
    assert clean(text) == plain


def test_a_citation_of_d_1063_for_a_point_of_d_1066_names_that_point() -> None:
    assert clean("D-1063 (a protocol for every outside service); QA-7.") == (
        "C12 of D-1066 (a protocol for every outside service); QA-7."
    )


def test_look_alike_quotes_and_dashes_become_plain_ones() -> None:
    assert clean(f"the person{chr(0x2019)}s {chr(0x2013)} answer") == "the person's - answer"


def test_a_sentence_that_names_someone_leaves_the_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prose, "_FORBIDDEN", frozenset({_hashed("zorblat")}))

    assert clean("The field becomes Final. Zorblat answers it. The rule holds.") == (
        "The field becomes Final. The rule holds."
    )


def test_an_example_that_names_someone_leaves_and_its_sentence_stays(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(prose, "_FORBIDDEN", frozenset({_hashed("zorblat")}))

    assert clean("An assignment of one batch, such as Zorblat's assignment.") == (
        "An assignment of one batch."
    )


@pytest.mark.parametrize(
    ("name", "words"),
    [("BackgroundTask", "background task"), ("GPSReading", "GPS reading"), ("Id", "id")],
)
def test_a_class_name_reads_as_words(name: str, words: str) -> None:
    assert spaced(name) == words


@pytest.mark.parametrize(
    ("items", "sentence"),
    [([], ""), (["a"], "a"), (["a", "b"], "a and b"), (["a", "b", "c"], "a, b and c")],
)
def test_items_join_as_a_sentence_does(items: list[str], sentence: str) -> None:
    assert listed(items) == sentence


def test_a_docstring_keeps_every_line_within_one_hundred_characters() -> None:
    doc = Doc("Cancels a task that is running or waiting.")
    doc.section("Args", [("task", "A task with this identifier waits behind her. " * 6)])

    lines = doc.render(8).splitlines()

    assert lines[0] == '        """Cancels a task that is running or waiting.'
    assert max(len(line) for line in lines) <= 100
    assert lines[-1] == '        """'


def _source() -> SourceFile:
    return SourceFile(module="pacha.probe", resolve=lambda name, _: Symbol("pacha.kinds", name))


def test_a_flag_and_the_parameters_after_it_pass_by_keyword() -> None:
    signature = Signature(
        name="set_read",
        params=(("notice", TypeExpr("NoticeId"), False), ("read", TypeExpr("bool"), False)),
        returns=TypeExpr("None"),
    )

    text = render_method(_source(), signature, Doc("Marks a notice."), form=Form.BODY, reason="")

    assert "def set_read(self, notice: " in text
    assert ", *, read: bool) -> None:" in text


def test_six_parameters_carry_the_reason_that_silences_the_count() -> None:
    params = tuple((f"part_{n}", TypeExpr("int"), False) for n in range(6))
    signature = Signature(name="combine", params=params, returns=TypeExpr("int"))

    text = render_method(_source(), signature, Doc("Adds."), form=Form.BODY, reason="Fixed here.")

    assert text.splitlines()[0].endswith(
        "  # noqa: PLR0913, PLR0917"
        "  # pylint: disable=too-many-arguments,too-many-positional-arguments  # Fixed here."
    )


def test_a_line_with_two_silencing_comments_gives_its_reason_after_the_last() -> None:
    signature = Signature(
        name="list_tasks",
        params=(("filter", TypeExpr("int"), False),),
        returns=TypeExpr("None"),
    )

    text = render_method(
        _source(), signature, Doc("Lists."), form=Form.BODY, reason="The design fixes it."
    )

    line = next(line for line in text.splitlines() if "filter:" in line)
    assert line.endswith(
        "  # noqa: A002  # pylint: disable=redefined-builtin  # The design fixes it."
    )
    assert find_silencings(PurePosixPath("probe.py"), f"def f(\n{line}\n):\n    pass\n") == []


def test_a_left_out_optional_or_frozenset_parameter_takes_a_default_by_keyword() -> None:
    method = Method(
        name="create",
        kind="create",
        params=("holder: PersonId", "time_limit: Optional[Duration]", "tracks: frozenset[TrackId]"),
        returns="Assignment",
        omitted=("time_limit", "tracks"),
    )

    text = render_method(
        _source(), method_signature(method), Doc("Creates."), form=Form.BODY, reason=""
    )

    assert "def create(self, holder: " in text
    assert ", *, time_limit: " in text
    assert " | None = None, tracks: " in text
    assert "] = frozenset()) -> " in text


def test_a_left_out_mandatory_parameter_takes_no_default() -> None:
    method = Method(
        name="create",
        kind="create",
        params=("batch_size: int",),
        returns="TrainingRun",
        omitted=("batch_size",),
    )

    assert method_signature(method).defaults == frozenset()


def test_a_message_leaves_out_the_parameters_that_no_keyword_name_or_position_gives() -> None:
    params = ("holder: PersonId", "assigned_by: PersonId", "time_limit: Duration", "batch: Batch")

    assert left_out(params, ["holder", "assigned_by=holder", "batch=self"]) == {"time_limit"}
    assert left_out(params, ["holder", "coordinator", "limit"]) == {"batch"}
    assert left_out(("*records: Record",), []) == set()


def test_an_argument_marked_optional_gives_its_parameter_by_name() -> None:
    params = (
        "camera: Optional[Camera]",
        "station: Optional[Station]",
        "period: Optional[Interval]",
        "ending_event: Optional[CameraEvent]",
    )

    assert left_out(params, ["ending_event?=new_event", "period?=(start=s, end=e)"]) == {
        "camera",
        "station",
    }


@pytest.mark.parametrize(
    ("users", "text"),
    [
        (["BackgroundTask"], "BackgroundTask uses it."),
        (["Medium", "Card"], "Card and Medium use it."),
    ],
)
def test_the_verb_agrees_with_the_number_of_classes_that_use_a_type(
    users: list[str],
    text: str,
) -> None:
    assert users_sentence(users) == text


@pytest.mark.parametrize(
    ("goal", "bare", "had_actor"),
    [
        ("The ML practitioner deletes a run.", "Deletes a run.", True),
        ("An expert or a coordinator adds values.", "Adds values.", True),
        ("PACHA posts the notice.", "Posts the notice.", True),
        ("Returns the run.", "Returns the run.", False),
    ],
)
def test_the_actor_leaves_a_goal_and_its_verb_opens_it(
    goal: str,
    bare: str,
    *,
    had_actor: bool,
) -> None:
    assert without_actor(goal) == (bare, had_actor)


def test_words_compare_without_articles_pronouns_hyphens_or_endings() -> None:
    assert words_of("the trap-nights it counted") == words_of("a trap night that counts")


@pytest.mark.parametrize(
    ("summary", "rest", "goal"),
    [
        (
            "Creates a survey with its name, period, design and contributors.",
            "",
            "The coordinator creates a survey with its name, period, design and contributors.",
        ),
        (
            "Returns the folder that holds the exported files of a dataset version.",
            "",
            "Returns the folder that holds the exported files of the dataset version.",
        ),
        (
            "Gives up the retry of a task that failed or was interrupted.",
            "PACHA treats the task as cancelled and keeps only the whole units it had finished.",
            (
                "The person gives up the retry of a task that failed or was interrupted; PACHA "
                "treats it as cancelled."
            ),
        ),
    ],
)
def test_a_goal_that_repeats_the_summary_and_its_rest_leaves(
    summary: str,
    rest: str,
    goal: str,
) -> None:
    table = GoalTable(texts={})

    assert table.statement(summary, rest, goal, "") == Statement(summary, "")
    assert not table.missing


def test_a_goal_whose_clause_the_postconditions_state_leaves() -> None:
    summary = "Cancels a training run that is queued, running, interrupted or out on an HPC."
    goal = (
        "The ML practitioner cancels a run that is queued, running, interrupted or out on an "
        "HPC; the run is Failed with the reason cancelada, and its checkpoint stays seven days."
    )
    sections = "The run is Failed. The reason is cancelada. The checkpoint stays seven days."

    assert GoalTable(texts={}).statement(summary, "", goal, sections) == Statement(summary, "")


def test_a_goal_that_holds_the_whole_summary_and_more_takes_its_place() -> None:
    summary = "Deletes a camera and keeps its record for restoring."
    goal = (
        "The coordinator deletes a camera and keeps its record for restoring; deployments "
        "that name it keep the reference."
    )

    statement = GoalTable(texts={}).statement(summary, "", goal, "")

    assert statement == Statement(
        "Deletes a camera and keeps its record for restoring; deployments that name it keep "
        "the reference.",
        "",
    )


def test_a_clause_that_adds_a_fact_stays_and_the_repeated_clause_leaves() -> None:
    summary = "Makes the model the current one for the job and supersedes the earlier one."
    goal = (
        "The expert makes the model the current one for the job; PACHA prepares the new "
        "model for inference."
    )

    statement = GoalTable(texts={}).statement(summary, "", goal, "")

    assert statement == Statement(summary, "PACHA prepares the new model for inference.")


@pytest.mark.parametrize(
    "goal",
    [
        (
            "The ML practitioner adds a new scope, with her reasons, to a pending retraining "
            "request."
        ),
        (
            "An expert changes the wording of a characteristic; every individual that carries "
            "it shows the new wording."
        ),
    ],
)
def test_a_goal_that_shares_a_quarter_of_its_words_needs_a_written_text(goal: str) -> None:
    table = GoalTable(texts={})

    table.statement("Changes a pending retraining scope and its wording.", "", goal, "")

    assert table.missing == {goal}


def test_a_written_text_states_what_the_goal_adds_to_its_summary() -> None:
    goal = "The ML practitioner withdraws a pending retraining request, giving her reason."
    table = GoalTable(texts={goal: "Only a pending request is withdrawn."})

    statement = table.statement("Withdraws a retraining request.", "", goal, "")

    assert statement.goal == "Only a pending request is withdrawn."
    assert table.used == {goal}


def test_a_kind_that_changes_a_method_says_so_and_points_to_the_open_point() -> None:
    text = kinds_text("Acceptance", [], "ModelDecision", abstract=False, changed=["summarise"])

    assert text == (
        "A kind of ModelDecision whose method summarise takes another signature; point O9 of "
        "docs/code-layout.md gives the decision (C11 of D-1066)."
    )


@pytest.mark.parametrize(
    ("children", "abstract", "text"),
    [
        (["NumberField"], False, "The one kind of Field is NumberField."),
        (
            ["ReviewBatch", "AnnotationBatch"],
            True,
            (
                "The kinds of Field are AnnotationBatch and ReviewBatch. Every field is one of "
                "these kinds."
            ),
        ),
    ],
)
def test_a_general_class_names_its_kinds_with_a_verb_in_their_number(
    children: list[str],
    *,
    abstract: bool,
    text: str,
) -> None:
    assert kinds_text("Field", children, None, abstract=abstract) == text


def test_a_kind_that_keeps_every_signature_replaces_its_general_class_everywhere() -> None:
    text = kinds_text("Rejection", [], "ModelDecision", abstract=False)

    assert text == "A kind of ModelDecision, which it can replace everywhere (C11 of D-1066)."


def test_an_enumeration_value_keeps_its_en_dash_as_an_escape() -> None:
    line = member_line(f"hierarchical Dawid{chr(0x2013)}Skene")

    assert line == '    HIERARCHICAL_DAWID_SKENE = "hierarchical Dawid\\u2013Skene"'


@pytest.mark.parametrize(
    ("value", "name"),
    [
        ("CamtrapRRecordTable", "CAMTRAP_R_RECORD_TABLE"),
        ("CamtrapRTables", "CAMTRAP_R_TABLES"),
        ("DesignAAndB", "DESIGN_A_AND_B"),
        ("DesignAAndBWithStressTests", "DESIGN_A_AND_B_WITH_STRESS_TESTS"),
        ("GPSReading", "GPS_READING"),
        ("PickedFromCard", "PICKED_FROM_CARD"),
        ("not counted", "NOT_COUNTED"),
    ],
)
def test_a_member_name_keeps_each_word_one_letter_words_and_acronyms_included(
    value: str,
    name: str,
) -> None:
    assert member_name(value) == name


def test_an_enumeration_value_that_names_someone_stops_the_generator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(prose, "_FORBIDDEN", frozenset({_hashed("zorblat")}))

    with pytest.raises(ValueError, match="names someone"):
        member_line("zorblat")


def test_a_decision_about_the_work_on_the_documents_stays_out_of_an_enumeration() -> None:
    model = ModelEnumeration(
        name="AnswerState",
        values=("Current", "Superseded"),
        decisions=(
            ModelDecision(id="D-1081", what="A second audit checks the documents."),
            ModelDecision(id="D-517", what="UC-06 approved: a split ends the batches."),
        ),
    )

    assert value_decisions(model) == "A split ends the batches (D-517)."


def test_an_enumeration_summary_names_its_first_use_and_the_others() -> None:
    uses = [
        ("field", "FieldValueView.status"),
        ("argument", "status of list_values"),
        ("result", "get_status"),
    ]

    assert enumeration_summary("ValueStatus", uses) == (
        "The values that FieldValueView.status takes. The same values serve the argument "
        "status of list_values and the result of get_status."
    )


def test_the_model_and_the_contracts_add_values_in_the_catalog_form() -> None:
    values, sources = merged_values(
        ["VisitEntry", "PickedFromCard"],
        ["visit entry", "picked from the card", "arrival photo"],
        ["ArrivalPhoto", "CannotContinue"],
    )

    assert values == ["VisitEntry", "PickedFromCard", "ArrivalPhoto", "CannotContinue"]
    assert sources == [("ArrivalPhoto", "the conceptual model"), ("CannotContinue", "a contract")]


def test_a_contract_phrase_names_the_values_it_adds_to_a_catalog_enumeration() -> None:
    text = "read as a StopReason, which adds WeightsDeleted and CannotContinue to the catalog's"

    assert added_values([text]) == {"StopReason": ["WeightsDeleted", "CannotContinue"]}


def test_a_glossary_row_gives_its_term_and_its_definition(tmp_path: Path) -> None:
    page = tmp_path / "glossary.md"
    page.write_text(
        "| Term | Spanish | Definition | Example |\n"
        "| --- | --- | --- | --- |\n"
        "| record file (of a computer) | archivo | The file of [D-581](decisions.md#x). | A |\n",
        encoding="utf-8",
    )

    assert read_glossary(page) == {"record file": "The file of D-581."}


def test_a_file_changed_after_the_last_run_stays_as_it_is(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(output, "LEDGER", tmp_path / "generated.json")
    first = [("src/sample.py", '"""A sample."""\n\nVALUE = 1\n')]
    output.write_files(tmp_path, first, dry_run=False)
    (tmp_path / "src" / "sample.py").write_text('"""A sample."""\n\nVALUE = 2\n')

    outcome = output.write_files(
        tmp_path, [("src/sample.py", '"""A sample."""\n\nVALUE = 3\n')], dry_run=False
    )

    assert outcome.kept == ["src/sample.py"]
    assert (tmp_path / "src" / "sample.py").read_text().endswith("VALUE = 2\n")


def test_an_untouched_file_takes_the_new_text_and_the_ledger_its_fingerprint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(output, "LEDGER", tmp_path / "generated.json")
    output.write_files(
        tmp_path, [("src/sample.py", '"""A sample."""\n\nVALUE = 1\n')], dry_run=False
    )

    outcome = output.write_files(
        tmp_path, [("src/sample.py", '"""A sample."""\n\nVALUE = 3\n')], dry_run=False
    )

    written = (tmp_path / "src" / "sample.py").read_text()
    ledger = json.loads((tmp_path / "generated.json").read_text())
    assert outcome.written == ["src/sample.py"]
    assert ledger["src/sample.py"] == hashlib.sha256(written.encode()).hexdigest()
