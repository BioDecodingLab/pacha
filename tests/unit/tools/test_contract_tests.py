"""Tests of tools/contract_tests, which writes one operation contract test per operation.

Each test writes a small design folder of its own, with invented contracts on operations that
the code already holds, so the generated files import real services and exception classes.
"""

import ast
import hashlib
import importlib.util
import json
from collections.abc import Mapping
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation import errors
from tests.contracts.operations.contract import ClauseKind, Contract, Definition
from tools.contract_tests.__main__ import main
from tools.contract_tests.render import (
    WIDTH,
    ContractsFile,
    ModelNames,
    Placed,
    _literal,
    package_of,
    problems_of,
    read_contracts,
    read_model_names,
    render_test,
)
from tools.skeletons import prose

_TAKE: Mapping[str, object] = {
    "op": "take_batch",
    "cqs": "command",
    "goal": "An invented annotator takes a batch on offer.",
    "def": [
        {"name": "a_batch", "expr": "batches[batch]", "reads": "own store", "basis": "s13.3.1.4"},
        {"name": "a_person", "expr": "PeopleView[holder]", "reads": "BC2 view", "basis": "D-1038"},
        {"name": "a_task", "expr": "tasks[task]", "reads": "own store, a design item of S12"},
    ],
    "pre": [
        {
            "id": "P1",
            "kind": "parameter",
            "param": "holder",
            "text": "A person with this identifier exists.",
            "ocl": "a_person->notEmpty()",
            "source": ["UC-01 pre"],
        }
    ],
    "exceptions": [
        {
            "id": "X1",
            "name": "BatchNothingLeftForHolder",
            "condition": "The batch holds nothing left for the person.",
            "ocl": "not a_batch.onOffer IMPLIES raise BatchNothingLeftForHolder",
            "source": ["UC-01 E2"],
        }
    ],
    "post": [
        {"id": "Q1", "text": "A new batch assignment exists.", "ocl": "x", "guard": None},
        {"id": "Q2", "text": "The batch holds it.", "ocl": "y", "guard": "the batch was empty"},
        {"id": "Q3", "text": "It is open.", "ocl": "z", "guard": "a_batch.onOffer is true"},
    ],
    "result": None,
}
_OPEN: Mapping[str, object] = {
    "op": "get_open_assignment",
    "cqs": "query",
    "goal": "Returns the person's open assignment.",
    "result": {"body": "open_ones->any(true)", "fields": [{"field": "batch", "from": "a.id"}]},
}


_MODEL: Mapping[str, object] = {
    "concepts": [{"id": "C12", "name": "ConsensusRule"}, {"id": "C20", "name": "Organisation"}],
    "associations": [{"id": "A7", "a": "Batch", "end_b": {"role": "assignments"}}],
}
_NAMES = ModelNames({"C12": "ConsensusRule", "C20": "Organisation", "A7": "Batch.assignments"})

_CITING = "C20.idleDays bounds A7 (C12 of D-1066)"
"""A design text that cites a concept, an association and a point of a decision."""

_CITING_TAKE: Mapping[str, object] = {
    **_TAKE,
    "goal": f"An invented annotator takes a batch, and {_CITING}.",
    "def": [{"name": "a_batch", "expr": "batches[batch]", "reads": f"own store, {_CITING}"}],
    "pre": [{"id": "P1", "text": _CITING, "ocl": "x"}],
    "exceptions": [
        {"id": "X1", "name": "BatchNothingLeftForHolder", "condition": _CITING, "ocl": "x"}
    ],
    "post": [{"id": "Q1", "text": _CITING, "ocl": "y", "guard": _CITING}],
}
"""A contract whose every text that the generator rewrites cites the model's codes."""

_FORBIDDEN_WORD = "zorblat"
"""An invented word that a test forbids, since the real forbidden list holds only digests."""


def _hashed(word: str) -> str:
    """Return a word's digest in the form of the forbidden list of tools/skeletons/prose.py."""
    return hashlib.sha256(word.encode()).hexdigest()[:24]


def _design(root: Path, *contracts: Mapping[str, object]) -> Path:
    folder = root / "design"
    path = folder / "p4" / "design" / "contracts_BC1a.json"
    path.parent.mkdir(parents=True)
    body = {"service": "Annotation", "contracts": list(contracts)}
    path.write_text(json.dumps(body), encoding="utf-8")
    (folder / "model").mkdir()
    (folder / "model" / "model.json").write_text(json.dumps(_MODEL), encoding="utf-8")
    return folder


def _contract_of(text: str, folder: Path) -> Contract:
    """Import a generated file's text as a module and return the contract it declares."""
    path = folder / "test_generated.py"
    path.write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("test_generated", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    found = module.CONTRACT
    assert isinstance(found, Contract)
    return found


def test_a_generated_file_declares_every_clause_with_its_class_guard_and_kind(
    tmp_path: Path,
) -> None:
    contracts = read_contracts(_design(tmp_path, _TAKE), "BC1a")

    text = render_test(contracts.contracts[0], Placed("annotation", "Annotation"), _NAMES)

    contract = _contract_of(text, tmp_path)

    assert [clause.identifier for clause in contract.clauses] == ["P1", "X1", "Q1", "Q2", "Q3"]
    assert contract.of_kind(ClauseKind.EXCEPTION)[0].error is errors.BatchNothingLeftForHolder
    assert contract.of_kind(ClauseKind.PRECONDITION)[0].text.endswith("(UC-01 pre).")
    assert contract.of_kind(ClauseKind.POSTCONDITION)[1].guard == "the batch was empty"
    assert not contract.query


def test_a_generated_file_defines_each_name_that_its_clauses_use(tmp_path: Path) -> None:
    contracts = read_contracts(_design(tmp_path, _TAKE), "BC1a")

    text = render_test(contracts.contracts[0], Placed("annotation", "Annotation"), _NAMES)

    contract = _contract_of(text, tmp_path)
    assert contract.definitions == (
        Definition("a_batch", "batches[batch]", "own store"),
        Definition("a_person", "PeopleView[holder]", "BC2 view"),
        Definition("a_task", "tasks[task]", "own store"),
    )


@pytest.mark.parametrize(
    "guard",
    [
        "trigger = #Request or trigger = #UrgentAct",
        "a_batch.onOffer is true",
        "offer->notEmpty()",
        "the batch was empty",
    ],
)
def test_a_guard_keeps_the_case_and_the_end_that_the_design_gives_it(
    tmp_path: Path, guard: str
) -> None:
    post = [{"id": "Q1", "text": "The batch holds it.", "ocl": "y", "guard": guard}]
    contracts = read_contracts(_design(tmp_path, {**_TAKE, "post": post}), "BC1a")

    text = render_test(contracts.contracts[0], Placed("annotation", "Annotation"), _NAMES)

    (outcome,) = _contract_of(text, tmp_path).of_kind(ClauseKind.POSTCONDITION)
    assert outcome.guard == guard


@pytest.mark.parametrize(
    "place", ["precondition", "exception", "postcondition", "guard", "goal", "reads"]
)
def test_a_code_of_the_model_becomes_its_name_in_every_text_that_cites_it(
    tmp_path: Path, place: str
) -> None:
    design = _design(tmp_path, _CITING_TAKE)
    contracts = read_contracts(design, "BC1a")

    text = render_test(contracts.contracts[0], Placed("annotation", "Annotation"), _NAMES)

    contract = _contract_of(text, tmp_path)
    precondition, raised, outcome = contract.clauses
    docstring = ast.get_docstring(ast.parse(text)) or ""
    texts = {
        "precondition": precondition.text,
        "exception": raised.text,
        "postcondition": outcome.text,
        "guard": outcome.guard or "",
        "goal": " ".join(docstring.split()),
        "reads": contract.definitions[0].reads or "",
    }
    assert read_model_names(design) == _NAMES
    assert "Organisation.idleDays bounds Batch.assignments (C12 of D-1066)" in texts[place]


def test_a_code_that_the_model_lacks_stays_as_it_is() -> None:
    assert _NAMES.named("own store, A9, C20") == "own store, A9, Organisation"


def test_a_goal_that_opens_with_a_verb_takes_the_operation_as_its_subject() -> None:
    contracts = ContractsFile.model_validate({"service": "Annotation", "contracts": [_OPEN]})

    text = render_test(contracts.contracts[0], Placed("annotation", "Annotation"), _NAMES)

    assert "\n\nThe operation returns the person's open assignment. The generator" in text


def test_a_query_gets_its_result_clause_and_no_import_of_errors(tmp_path: Path) -> None:
    contracts = read_contracts(_design(tmp_path, _OPEN), "BC1a")

    text = render_test(contracts.contracts[0], Placed("annotation", "Annotation"), _NAMES)

    contract = _contract_of(text, tmp_path)
    (result,) = contract.of_kind(ClauseKind.RESULT)
    assert result.ocl == "open_ones->any(true)"
    assert result.text.endswith("its definition gives: batch.")
    assert contract.query
    assert "import errors" not in text
    assert "Definition" not in text


def test_an_operation_that_the_code_places_elsewhere_is_named() -> None:
    contracts = ContractsFile.model_validate({"service": "Annotation", "contracts": [_OPEN]})
    placements = {"get_open_assignment": Placed("media", "MediaService")}

    found = problems_of(contracts, placements, "annotation")

    assert found == ["get_open_assignment: not an operation of annotation.Annotation"]


@pytest.mark.parametrize(
    ("design", "written"),
    [
        ("own store, partition lock (S12)", "own store, partition lock (strike S12)"),
        ("the run's progress record (S12; D-924)", "the run's progress record (strike S12; D-924)"),
        ("own store, a notice (strike S13)", "own store, a notice (strike S13)"),
    ],
)
def test_a_bare_strike_code_in_a_reads_text_takes_the_word_strike(
    tmp_path: Path, design: str, written: str
) -> None:
    defined = [{"name": "a_batch", "expr": "batches[batch]", "reads": design}]
    contracts = read_contracts(_design(tmp_path, {**_TAKE, "def": defined}), "BC1a")

    text = render_test(contracts.contracts[0], Placed("annotation", "Annotation"), _NAMES)

    assert _contract_of(text, tmp_path).definitions[0].reads == written


@given(
    st.lists(
        st.text(alphabet="abcdeé«»\"'\\ .,;:()-", min_size=1, max_size=150).filter(
            lambda word: " " not in word
        ),
        min_size=1,
        max_size=40,
    ),
    st.sampled_from([12, 16, 21]),
)
def test_a_split_literal_reads_back_as_its_text_within_the_line_width_even_for_long_words(
    words: list[str], indent: int
) -> None:
    text = " ".join(words)

    written = _literal(text, indent)

    assert ast.literal_eval(written) == text
    for line in written.splitlines()[1:]:
        assert len(line) <= WIDTH


@pytest.mark.parametrize(
    ("operation", "contract"),
    [
        pytest.param(
            "take_batch",
            {**_TAKE, "def": [{"name": _FORBIDDEN_WORD, "expr": "x", "reads": "own store"}]},
            id="definition-name",
        ),
        pytest.param(
            "take_batch",
            {**_TAKE, "def": [{"name": "a_batch", "expr": _FORBIDDEN_WORD, "reads": "own store"}]},
            id="definition-expression",
        ),
        pytest.param(
            "take_batch",
            {**_TAKE, "def": [{"name": "a_batch", "expr": "x", "reads": _FORBIDDEN_WORD}]},
            id="definition-reads",
        ),
        pytest.param(
            "take_batch",
            {**_TAKE, "pre": [{"id": "P1", "text": "t", "ocl": _FORBIDDEN_WORD}]},
            id="precondition",
        ),
        pytest.param(
            "take_batch",
            {
                **_TAKE,
                "exceptions": [
                    {
                        "id": "X1",
                        "name": "BatchNothingLeftForHolder",
                        "condition": "c",
                        "ocl": _FORBIDDEN_WORD,
                    }
                ],
            },
            id="exception",
        ),
        pytest.param(
            "take_batch",
            {**_TAKE, "post": [{"id": "Q1", "text": "t", "ocl": _FORBIDDEN_WORD, "guard": None}]},
            id="postcondition",
        ),
        pytest.param(
            "get_open_assignment",
            {**_OPEN, "result": {"body": _FORBIDDEN_WORD, "fields": []}},
            id="result",
        ),
    ],
)
def test_a_formal_clause_that_names_someone_stops_the_command_before_any_write(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    contract: Mapping[str, object],
) -> None:
    # The forbidden list holds only digests (D-1082), so the test forbids an invented word.
    monkeypatch.setattr(prose, "_FORBIDDEN", frozenset({_hashed(_FORBIDDEN_WORD)}))
    design = _design(tmp_path, contract)
    root = tmp_path / "repo"

    status = main(["--design", str(design), "--module", "BC1a", "--root", str(root)])

    assert status == 1
    assert f"{operation}: a formal clause names someone" in capsys.readouterr().out
    assert not root.exists()


def test_each_contracts_file_belongs_to_one_module_and_an_unknown_one_to_none() -> None:
    assert package_of("BC1a") == package_of("BC1b") == "annotation"
    assert package_of("BC5") == "media"
    with pytest.raises(KeyError):
        package_of("BC9")


def test_the_command_writes_each_test_and_removes_a_stale_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design = _design(tmp_path, _TAKE, _OPEN)
    root = tmp_path / "repo"
    stale = root / "tests" / "contracts" / "operations" / "bc1a" / "test_gone.py"
    stale.parent.mkdir(parents=True)
    stale.write_text('"""An operation that the contracts no longer hold."""\n', encoding="utf-8")

    status = main(["--design", str(design), "--module", "BC1a", "--root", str(root)])

    assert status == 0
    folder = stale.parent
    assert sorted(path.name for path in folder.iterdir()) == [
        "test_get_open_assignment.py",
        "test_take_batch.py",
    ]
    assert "written 2, removed 1, tests 2" in capsys.readouterr().out


def test_a_dry_run_reports_and_writes_nothing(tmp_path: Path) -> None:
    design = _design(tmp_path, _TAKE)
    root = tmp_path / "repo"

    status = main(["--design", str(design), "--module", "BC1a", "--root", str(root), "--dry-run"])

    assert status == 0
    assert not root.exists()


def test_a_contract_on_an_unknown_operation_stops_the_command_before_any_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design = _design(tmp_path, _TAKE, {**_OPEN, "op": "count_invented_owls"})
    root = tmp_path / "repo"

    status = main(["--design", str(design), "--module", "BC1a", "--root", str(root)])

    assert status == 1
    assert "count_invented_owls: not an operation" in capsys.readouterr().out
    assert not root.exists()
