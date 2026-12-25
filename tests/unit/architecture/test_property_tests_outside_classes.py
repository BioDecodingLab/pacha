"""Tests that no method of a test class carries Hypothesis's `@given`.

mutmut 3.8.1 calls `pytest.main` twice in one process: its stats run, then its clean run. The
test modules stay loaded between the two, so a test decorated with `@given` keeps the instance
of its class from the first run. pytest makes a new instance for the second run, and Hypothesis
then fails its health check «differing_executors». mutmut stops at that first failure and checks
no mutant. In the nightly run of 25 November 2026, one such method stopped the clean run after
9,517 passing tests, and the score stayed at 0% (D-1119). tools/mutation_run.py now gives each
of the two runs processes of its own, but `mutmut run` alone still fails on such a method. A
property test is therefore a module function, or a function nested inside a test, as the
Annotation tests write theirs.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TESTS = ROOT / "tests"


def _is_given(decorator: ast.expr) -> bool:
    """Tell whether a decorator is Hypothesis's `given`, called or not, bare or qualified."""
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(target, ast.Name):
        return target.id == "given"
    return isinstance(target, ast.Attribute) and target.attr == "given"


def given_methods(source: str) -> Iterator[tuple[str, int]]:
    """Give each method of a class in the source that carries `@given`.

    Args:
        source: The text of a Python module.

    Yields:
        The qualified name of each such method, such as `TestPattern.test_reads`, with the line
        of its `def`. A function nested inside a method gets a fresh wrapper at each call, so it
        is no method and never appears.
    """
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ClassDef):
            continue
        for member in node.body:
            if not isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            if any(_is_given(item) for item in member.decorator_list):
                yield f"{node.name}.{member.name}", member.lineno


def test_no_test_class_holds_a_method_with_given() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{line} {name}"
        for path in sorted(TESTS.rglob("*.py"))
        for name, line in given_methods(path.read_text(encoding="utf-8"))
    ]

    assert found == []


def test_a_method_with_given_is_found_bare_qualified_or_called() -> None:
    source = (
        "class TestPattern:\n"
        "    @given(st.integers())\n"
        "    def test_bare(self, number): ...\n"
        "    @hypothesis.given(number=st.integers())\n"
        "    def test_qualified(self, number): ...\n"
        "    @settings(max_examples=5)\n"
        "    @given\n"
        "    async def test_uncalled(self): ...\n"
    )

    found = list(given_methods(source))

    assert found == [
        ("TestPattern.test_bare", 3),
        ("TestPattern.test_qualified", 5),
        ("TestPattern.test_uncalled", 8),
    ]


def test_a_module_function_or_a_nested_property_is_no_method() -> None:
    source = (
        "@given(st.integers())\n"
        "def test_module(number): ...\n"
        "class TestPattern:\n"
        "    def test_nested(self):\n"
        "        @given(st.integers())\n"
        "        def check(number): ...\n"
        "        check()\n"
        "    @pytest.mark.parametrize('n', [1])\n"
        "    def test_other_decorator(self, n): ...\n"
    )

    assert not list(given_methods(source))
