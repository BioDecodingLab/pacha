"""Tests of the filter that lets npm audit pass an advisory of the window's tools."""

import json
import stat
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from tools.npm_audit_exceptions import (
    MAX_LAPSE,
    Advisory,
    AdvisoryId,
    ExceptedAdvisory,
    NpmRegistry,
    RegistryError,
    Severity,
    UnreadableRangeError,
    check,
    in_range,
    judge,
    main,
    read_advisories,
    read_exceptions,
    run,
)

_ROOT = Path(__file__).resolve().parents[3]
_ADVISORY = "GHSA-fc5q-39xc-vjpf"
_ADDED = date(2026, 11, 17)
_LAPSES = date(2026, 12, 17)


@dataclass
class _FakeRegistry:
    releases: dict[str, str]
    asked: list[str] = field(default_factory=list)

    def latest_release(self, package: str) -> str:
        self.asked.append(package)
        if package not in self.releases:
            msg = f"npm view {package} named no release"
            raise RegistryError(msg)
        return self.releases[package]


def _advisory_object(
    package: str, identifier: str, severity: str = "high", vulnerable_range: str = "<=4.0.7"
) -> dict[str, object]:
    return {
        "source": 1,
        "name": package,
        "dependency": package,
        "title": f"{package} runs for a long time on a crafted pattern",
        "url": f"https://github.com/advisories/{identifier}",
        "severity": severity,
        "cwe": ["CWE-1333"],
        "range": vulnerable_range,
    }


def _vulnerability(
    package: str,
    severity: str,
    via: list[object],
    *,
    fix_available: bool | dict[str, object] = False,
) -> dict[str, object]:
    return {
        "name": package,
        "severity": severity,
        "isDirect": False,
        "via": via,
        "effects": [],
        "range": "*",
        "nodes": [f"node_modules/{package}"],
        "fixAvailable": fix_available,
    }


def _report(*vulnerabilities: dict[str, object]) -> str:
    return json.dumps(
        {
            "auditReportVersion": 2,
            "vulnerabilities": {entry["name"]: entry for entry in vulnerabilities},
            "metadata": {},
        }
    )


# The report of 17 November 2026 in short: picomatch carries the advisory, and vite is
# flagged only through picomatch. As picomatch's fix, npm offers a downgrade, vite 6.2.7 on
# some runs and vitest 3.1.4 on others; this fixture keeps vite's.
_DOWNGRADE: dict[str, object] = {"name": "vite", "version": "6.2.7", "isSemVerMajor": True}
_PICOMATCH = _vulnerability(
    "picomatch", "high", [_advisory_object("picomatch", _ADVISORY)], fix_available=_DOWNGRADE
)
_VITE_THROUGH_PICOMATCH = _vulnerability("vite", "high", ["picomatch"], fix_available=_DOWNGRADE)
_CLEAN = _report()


def _entry(**changes: object) -> ExceptedAdvisory:
    fields: dict[str, object] = {
        "advisory": AdvisoryId(_ADVISORY),
        "package": "picomatch",
        "reason": "Only the build and test tools require it.",
        "issue": 324,
        "added": _ADDED,
        "lapses": _LAPSES,
    }
    fields.update(changes)
    return ExceptedAdvisory.model_validate(fields)


def _picomatch_advisory(
    *, fix_offered: bool = False, vulnerable_range: str = "<=4.0.7"
) -> Advisory:
    return Advisory(
        advisory=AdvisoryId(_ADVISORY),
        package="picomatch",
        title="picomatch runs for a long time on a crafted pattern",
        severity=Severity.HIGH,
        vulnerable_range=vulnerable_range,
        fix_offered=fix_offered,
    )


def _judge(
    advisory: Advisory,
    entry: ExceptedAdvisory | None,
    *,
    shipped_pass: bool = True,
    today: date = _ADDED,
    latest: str = "4.0.7",
) -> bool:
    registry = _FakeRegistry({"picomatch": latest})
    return judge(advisory, entry, shipped_pass=shipped_pass, today=today, registry=registry).passed


# Condition 1: the exceptions file lists the advisory with every field.


def test_the_committed_exceptions_file_reads() -> None:
    text = (_ROOT / "window" / "audit-exceptions.json").read_text(encoding="utf-8")

    entries = read_exceptions(text)

    assert all(entry.reason and entry.issue > 0 for entry in entries)


def test_an_advisory_that_no_entry_lists_fails() -> None:
    assert not _judge(_picomatch_advisory(), None)


def test_an_entry_for_another_package_lets_nothing_pass() -> None:
    advisories = read_advisories(_report(_PICOMATCH))

    verdicts = check(
        [_entry(package="micromatch")],
        advisories,
        (),
        today=_ADDED,
        registry=_FakeRegistry({"picomatch": "4.0.7"}),
    )

    assert not verdicts[0].passed


def test_an_entry_without_a_reason_is_refused() -> None:
    with pytest.raises(ValidationError):
        _entry(reason="")


def test_an_entry_without_a_valid_identifier_is_refused() -> None:
    with pytest.raises(ValidationError):
        _entry(advisory=AdvisoryId("CVE-2026-0001"))


def test_an_entry_without_an_issue_is_refused() -> None:
    with pytest.raises(ValidationError):
        _entry(issue=0)


def test_a_lapse_date_thirty_days_after_the_entry_is_allowed() -> None:
    assert _entry(lapses=_ADDED + MAX_LAPSE).lapses == date(2026, 12, 17)


def test_a_lapse_date_thirty_one_days_after_the_entry_is_refused() -> None:
    with pytest.raises(ValidationError, match="at most 30 days later"):
        _entry(lapses=_ADDED + MAX_LAPSE + timedelta(days=1))


def test_a_lapse_date_before_the_entry_is_refused() -> None:
    with pytest.raises(ValidationError):
        _entry(lapses=_ADDED - timedelta(days=1))


def test_one_advisory_of_one_package_appears_once_in_the_file() -> None:
    entry = {
        "advisory": _ADVISORY,
        "package": "picomatch",
        "reason": "Tools only.",
        "issue": 324,
        "added": "2026-11-17",
        "lapses": "2026-12-17",
    }

    with pytest.raises(ValidationError, match="appears twice"):
        read_exceptions(json.dumps({"exceptions": [entry, entry]}))


# Condition 2: no fixed release exists.


def test_an_advisory_without_a_fixed_release_passes() -> None:
    assert _judge(_picomatch_advisory(), _entry(), latest="4.0.7")


def test_an_advisory_that_npm_audit_fix_can_fix_fails() -> None:
    assert not _judge(_picomatch_advisory(fix_offered=True), _entry())


def test_an_advisory_fails_once_the_latest_release_leaves_its_range() -> None:
    advisory = _picomatch_advisory()
    registry = _FakeRegistry({"picomatch": "4.0.8"})

    verdict = judge(advisory, _entry(), shipped_pass=True, today=_ADDED, registry=registry)

    assert not verdict.passed
    assert "4.0.8, lies outside <=4.0.7" in verdict.line


def test_an_advisory_fails_when_the_registry_names_no_release() -> None:
    advisory = _picomatch_advisory()
    registry = _FakeRegistry({})

    verdict = judge(advisory, _entry(), shipped_pass=True, today=_ADDED, registry=registry)

    assert not verdict.passed


def test_an_advisory_whose_range_the_filter_cannot_read_fails() -> None:
    assert not _judge(_picomatch_advisory(vulnerable_range="^4.0.0"), _entry())


def test_npm_offers_a_downgrade_of_vite_which_counts_as_no_fix() -> None:
    advisories = read_advisories(_report(_PICOMATCH))

    assert not advisories[0].fix_offered


def test_npm_audit_fix_counts_as_a_fix_when_npm_reports_true() -> None:
    fixable = _vulnerability(
        "picomatch", "high", [_advisory_object("picomatch", _ADVISORY)], fix_available=True
    )

    advisories = read_advisories(_report(fixable))

    assert advisories[0].fix_offered


# Condition 3: the audit of the shipped packages passes with no exception.


def test_an_excepted_advisory_fails_while_a_shipped_package_fails_the_audit() -> None:
    assert not _judge(_picomatch_advisory(), _entry(), shipped_pass=False)


def test_a_shipped_flaw_of_high_severity_fails_every_excepted_advisory() -> None:
    shipped = read_advisories(
        _report(_vulnerability("ws", "high", [_advisory_object("ws", "GHSA-2222-3333-4444")]))
    )

    verdicts = check(
        [_entry()],
        read_advisories(_report(_PICOMATCH)),
        shipped,
        today=_ADDED,
        registry=_FakeRegistry({"picomatch": "4.0.7"}),
    )

    assert not verdicts[0].passed
    assert "shipped packages fail" in verdicts[0].line


def test_a_shipped_flaw_of_moderate_severity_leaves_the_exception_in_force() -> None:
    shipped = read_advisories(
        _report(
            _vulnerability(
                "ws", "moderate", [_advisory_object("ws", "GHSA-2222-3333-4444", "moderate")]
            )
        )
    )

    verdicts = check(
        [_entry()],
        read_advisories(_report(_PICOMATCH)),
        shipped,
        today=_ADDED,
        registry=_FakeRegistry({"picomatch": "4.0.7"}),
    )

    assert verdicts[0].passed


# Condition 4: the lapse date has not passed.


def test_an_exception_passes_on_its_lapse_date() -> None:
    assert _judge(_picomatch_advisory(), _entry(), today=_LAPSES)


def test_an_exception_fails_the_day_after_its_lapse_date() -> None:
    assert not _judge(_picomatch_advisory(), _entry(), today=_LAPSES + timedelta(days=1))


def test_an_entry_dated_after_the_run_fails() -> None:
    entry = _entry(added=date(2027, 6, 1), lapses=date(2027, 7, 1))
    registry = _FakeRegistry({"picomatch": "4.0.7"})

    verdict = judge(
        _picomatch_advisory(), entry, shipped_pass=True, today=_ADDED, registry=registry
    )

    assert not verdict.passed
    assert "2027-06-01, lies after today" in verdict.line


# Packages flagged through an advisory, and the advisories that the check judges.


def test_a_package_flagged_only_through_an_excepted_advisory_passes_with_it() -> None:
    advisories = read_advisories(_report(_PICOMATCH, _VITE_THROUGH_PICOMATCH))

    verdicts = check(
        [_entry()],
        advisories,
        (),
        today=_ADDED,
        registry=_FakeRegistry({"picomatch": "4.0.7"}),
    )

    assert [verdict.passed for verdict in verdicts] == [True]


def test_a_package_with_an_advisory_of_its_own_still_fails() -> None:
    vite = _vulnerability(
        "vite", "high", ["picomatch", _advisory_object("vite", "GHSA-5555-6666-7777")]
    )
    advisories = read_advisories(_report(_PICOMATCH, vite))

    verdicts = check(
        [_entry()],
        advisories,
        (),
        today=_ADDED,
        registry=_FakeRegistry({"picomatch": "4.0.7"}),
    )

    assert {verdict.line.split(" ", 1)[0]: verdict.passed for verdict in verdicts} == {
        _ADVISORY: True,
        "GHSA-5555-6666-7777": False,
    }


def test_an_advisory_of_moderate_severity_needs_no_entry() -> None:
    moderate = _vulnerability(
        "glob", "moderate", [_advisory_object("glob", "GHSA-3g3m-2fjr-6pw4", "moderate")]
    )

    verdicts = check(
        [],
        read_advisories(_report(moderate)),
        (),
        today=_ADDED,
        registry=_FakeRegistry({}),
    )

    assert not verdicts


def test_an_entry_that_no_advisory_matches_passes_and_says_it_can_go() -> None:
    verdicts = check([_entry()], (), (), today=_ADDED, registry=_FakeRegistry({}))

    assert verdicts[0].passed
    assert "no longer flagged" in verdicts[0].line


def test_an_advisory_listed_twice_under_one_package_is_read_once() -> None:
    twice = _vulnerability("picomatch", "high", [_advisory_object("picomatch", _ADVISORY)] * 2)

    advisories = read_advisories(_report(twice))

    assert [advisory.advisory for advisory in advisories] == [_ADVISORY]


def test_a_report_that_npm_wrote_after_an_error_fails_to_read() -> None:
    with pytest.raises(ValidationError):
        read_advisories(json.dumps({"error": {"code": "ENOTFOUND", "summary": "offline"}}))


# Ranges as advisories write them.


@given(
    st.tuples(st.integers(0, 20), st.integers(0, 20), st.integers(0, 20)),
    st.tuples(st.integers(0, 20), st.integers(0, 20), st.integers(0, 20)),
)
def test_an_upper_bound_holds_for_every_release_up_to_it(
    release: tuple[int, int, int], bound: tuple[int, int, int]
) -> None:
    version = ".".join(map(str, release))
    upper = ".".join(map(str, bound))

    assert in_range(version, f"<={upper}") == (release <= bound)


@pytest.mark.parametrize(
    ("version", "vulnerable_range", "inside"),
    [
        ("14.0.1", ">=9.0.0 <=14.0.1", True),
        ("14.0.2", ">=9.0.0 <=14.0.1", False),
        ("8.9.9", ">=9.0.0 <=14.0.1", False),
        ("2.0.3", "<1.2.3 || >=2.0.0 <2.0.5", True),
        ("1.5.0", "<1.2.3 || >=2.0.0 <2.0.5", False),
        ("11.0.1", ">=7.0.0 <11.0.1", False),
        ("11.0.0", ">=7.0.0 <11.0.1", True),
        ("7.0.0", ">=7.0.0 <11.0.1", True),
        ("6.9.9", ">=7.0.0 <11.0.1", False),
        ("4.0.7", "*", True),
        ("4.0.7", "=4.0.7", True),
        ("4.0.8", "=4.0.7", False),
        ("4.0.6", "=4.0.7", False),
        ("4.0.7", "4.0.7", True),
        ("4.0.8", "4.0.7", False),
        ("4.0.6", "4.0.7", False),
        ("4.0.7", ">4.0.7", False),
        ("4.0.8", ">4.0.7", True),
    ],
)
def test_a_range_joins_comparators_and_alternatives(
    version: str, vulnerable_range: str, *, inside: bool
) -> None:
    assert in_range(version, vulnerable_range) == inside


@pytest.mark.parametrize(
    ("version", "vulnerable_range"),
    [
        ("4.0.7", "^4.0.0"),
        ("4.0.7", "1.0.0 - 4.0.7"),
        ("4.0.7-beta.1", "<=4.0.7"),
        ("4.0.7", ""),
        ("4.0.7", "<1.0.0 ||"),
    ],
)
def test_a_form_that_the_filter_cannot_read_raises(version: str, vulnerable_range: str) -> None:
    with pytest.raises(UnreadableRangeError):
        in_range(version, vulnerable_range)


# The command line and npm.


def _files(tmp_path: Path, exceptions: str, report: str, shipped: str) -> tuple[Path, Path, Path]:
    paths = (tmp_path / "exceptions.json", tmp_path / "audit.json", tmp_path / "shipped.json")
    for path, text in zip(paths, (exceptions, report, shipped), strict=True):
        path.write_text(text, encoding="utf-8")
    return paths


def test_a_run_prints_each_passing_advisory_with_its_reason_and_lapse_date(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exceptions = json.dumps({"exceptions": [_entry().model_dump(mode="json")]})
    paths = _files(tmp_path, exceptions, _report(_PICOMATCH), _CLEAN)

    status = run(*paths, today=_ADDED, registry=_FakeRegistry({"picomatch": "4.0.7"}))

    assert status == 0
    assert capsys.readouterr().out == (
        f"{_ADVISORY} in picomatch (high) passes until 2026-12-17, tracked in issue #324:"
        " Only the build and test tools require it.\n"
    )


def test_a_run_fails_on_an_advisory_that_no_entry_lists(tmp_path: Path) -> None:
    paths = _files(tmp_path, '{"exceptions": []}', _report(_PICOMATCH), _CLEAN)

    status = run(*paths, today=_ADDED, registry=_FakeRegistry({"picomatch": "4.0.7"}))

    assert status == 1


def test_a_run_fails_when_npm_audit_wrote_no_report(tmp_path: Path) -> None:
    paths = _files(tmp_path, '{"exceptions": []}', '{"error": {}}', _CLEAN)

    status = run(*paths, today=_ADDED, registry=_FakeRegistry({}))

    assert status == 1


def test_a_clean_run_says_that_no_advisory_failed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _files(tmp_path, '{"exceptions": []}', _CLEAN, _CLEAN)

    status = main([str(path) for path in paths])

    assert status == 0
    assert capsys.readouterr().out == "npm audit: no advisory of high or critical severity\n"


def test_the_command_line_needs_three_files() -> None:
    assert main(["window/audit-exceptions.json"]) == 2


_POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake npm is a shell script, which Windows cannot run"
)


def _fake_npm(folder: Path, script: str, monkeypatch: pytest.MonkeyPatch) -> None:
    npm = folder / "npm"
    npm.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    npm.chmod(npm.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(folder))


@_POSIX_ONLY
def test_npm_names_the_latest_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_npm(tmp_path, 'test "$*" = "view picomatch version" && echo 4.0.7', monkeypatch)

    assert NpmRegistry(tmp_path).latest_release("picomatch") == "4.0.7"


@_POSIX_ONLY
def test_a_failing_npm_names_no_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_npm(tmp_path, "echo offline >&2; exit 1", monkeypatch)

    with pytest.raises(RegistryError, match="offline"):
        NpmRegistry(tmp_path).latest_release("picomatch")


@_POSIX_ONLY
def test_a_version_from_a_failing_npm_names_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_npm(tmp_path, "echo 4.0.7; exit 1", monkeypatch)

    with pytest.raises(RegistryError):
        NpmRegistry(tmp_path).latest_release("picomatch")


@_POSIX_ONLY
def test_an_npm_that_prints_nothing_names_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_npm(tmp_path, "exit 0", monkeypatch)

    with pytest.raises(RegistryError):
        NpmRegistry(tmp_path).latest_release("picomatch")


def test_a_computer_without_npm_names_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(RegistryError, match="not on the PATH"):
        NpmRegistry(tmp_path).latest_release("picomatch")
