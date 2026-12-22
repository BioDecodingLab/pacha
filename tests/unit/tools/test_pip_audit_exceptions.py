"""Tests of the filter that lets pip-audit pass a flaw without a fixed release."""

import http.client
import io
import json
import subprocess
import sys
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Final

import pytest

from tools.npm_audit_exceptions import AdvisoryId, ExceptedAdvisory, read_exceptions
from tools.pip_audit_exceptions import (
    AuditReport,
    Flaw,
    FlawId,
    IndexUnreadableError,
    LatestRelease,
    Pypi,
    check,
    judge,
    main,
    read_report,
    run,
)

ADVISORY: Final = FlawId("GHSA-rr9w-vmjp-9cg9")
CVE: Final = FlawId("CVE-2026-137940")
ADDED: Final = date(2026, 12, 22)
LAPSES: Final = date(2027, 1, 9)
FLAW: Final = Flaw(package="pillow", identifiers=frozenset({CVE, ADVISORY}), fix_versions=())
ENTRY: Final = ExceptedAdvisory(
    advisory=AdvisoryId(ADVISORY),
    package="pillow",
    reason="PACHA never calls ImageMath.",
    issue=908,
    added=ADDED,
    lapses=LAPSES,
)
# An invented flaw of another package, with an entry of its own.
OTHER_ADVISORY: Final = FlawId("GHSA-2222-3333-4444")
OTHER_FLAW: Final = Flaw(
    package="pi-heif", identifiers=frozenset({OTHER_ADVISORY}), fix_versions=()
)
OTHER_ENTRY: Final = ExceptedAdvisory(
    advisory=AdvisoryId(OTHER_ADVISORY),
    package="pi-heif",
    reason="PACHA never writes a HEIC photo.",
    issue=909,
    added=ADDED,
    lapses=LAPSES,
)
PASSES: Final = (
    "CVE-2026-137940, GHSA-rr9w-vmjp-9cg9 in pillow passes until 2027-01-09, tracked in"
    " issue #908: PACHA never calls ImageMath."
)
SKIPPED: Final = (
    "Dependency not found on PyPI and could not be audited: torch (2.15.0+cpu)",
    "Dependency not found on PyPI and could not be audited: torchvision (0.29.2+cpu)",
)
_ROOT = Path(__file__).resolve().parents[3]


@dataclass
class FakeIndex:
    """An index that answers from a table and fails on any package that the table lacks."""

    releases: Mapping[str, LatestRelease] = field(default_factory=dict)

    def latest(self, package: str) -> LatestRelease:
        """Give the table's release of a package."""
        if package not in self.releases:
            msg = f"PyPI did not describe {package}"
            raise IndexUnreadableError(msg)
        return self.releases[package]


STILL_FLAWED: Final = FakeIndex({"pillow": LatestRelease("13.0.0", frozenset({ADVISORY}))})


def _report(*packages: Mapping[str, object]) -> str:
    """Write a report on the packages, after the two that pip-audit cannot audit today."""
    skipped = [
        {"name": "torch", "skip_reason": SKIPPED[0]},
        {"name": "torchvision", "skip_reason": SKIPPED[1]},
    ]
    return json.dumps({"dependencies": [*skipped, *packages], "fixes": []})


def _audited(package: str, *vulns: Mapping[str, object]) -> dict[str, object]:
    return {"name": package, "version": "13.0.0", "vulns": list(vulns)}


def _reported(*fix_versions: str) -> dict[str, object]:
    return {
        "id": CVE,
        "aliases": [ADVISORY],
        "fix_versions": list(fix_versions),
        "description": "ImageMath divides without a check.",
    }


def _unlisted(identifier: str) -> dict[str, object]:
    return {"id": identifier, "aliases": [], "fix_versions": []}


def _without(field_name: str, item: Mapping[str, object]) -> dict[str, object]:
    return {name: value for name, value in item.items() if name != field_name}


def _entries_file(folder: Path, *entries: ExceptedAdvisory) -> Path:
    path = folder / "audit-exceptions.json"
    listed = [entry.model_dump(mode="json") for entry in entries]
    path.write_text(json.dumps({"exceptions": listed}), encoding="utf-8")
    return path


@pytest.mark.parametrize("today", [ADDED, date(2026, 12, 31), LAPSES])
def test_a_listed_flaw_without_a_fixed_release_passes_until_its_lapse_date(today: date) -> None:
    verdict = judge(FLAW, ENTRY, today=today, index=STILL_FLAWED)

    assert verdict.passed
    assert verdict.line == PASSES


@pytest.mark.parametrize(
    ("flaw", "entry", "today", "index", "cause"),
    [
        pytest.param(FLAW, None, ADDED, STILL_FLAWED, "no exception lists it", id="not-listed"),
        pytest.param(
            FLAW,
            ENTRY,
            ADDED - timedelta(days=1),
            STILL_FLAWED,
            "its entry starts only on 2026-12-22",
            id="before-its-entry",
        ),
        pytest.param(
            FLAW,
            ENTRY,
            LAPSES + timedelta(days=1),
            STILL_FLAWED,
            "its entry lapsed on 2027-01-09",
            id="lapsed",
        ),
        pytest.param(
            Flaw("pillow", FLAW.identifiers, ("12.3.1", "13.1.0")),
            ENTRY,
            ADDED,
            STILL_FLAWED,
            "pillow 12.3.1, 13.1.0 fixes it",
            id="the-advisory-names-a-fix",
        ),
        pytest.param(
            FLAW,
            ENTRY,
            ADDED,
            FakeIndex({"pillow": LatestRelease("13.1.0", frozenset({OTHER_ADVISORY}))}),
            "the latest release, pillow 13.1.0, is free of it",
            id="the-latest-release-is-free-of-it",
        ),
        pytest.param(
            FLAW,
            ENTRY,
            ADDED,
            FakeIndex(),
            "nothing tells whether a fixed release exists: PyPI did not describe pillow",
            id="pypi-gives-no-answer",
        ),
    ],
)
def test_a_flaw_fails_when_one_condition_does_not_hold(
    flaw: Flaw, entry: ExceptedAdvisory | None, today: date, index: FakeIndex, cause: str
) -> None:
    verdict = judge(flaw, entry, today=today, index=index)

    assert not verdict.passed
    assert verdict.line == f"CVE-2026-137940, GHSA-rr9w-vmjp-9cg9 in pillow fails: {cause}"


def test_an_entry_covers_its_own_package_and_advisory_only() -> None:
    other_package = Flaw("pi-heif", FLAW.identifiers, ())
    other_advisory = Flaw("pillow", OTHER_FLAW.identifiers, ())

    verdicts = check(
        [ENTRY, OTHER_ENTRY], [other_package, other_advisory], today=ADDED, index=STILL_FLAWED
    )

    assert [verdict.passed for verdict in verdicts] == [False, False, True, True]
    assert [verdict.line for verdict in verdicts[2:]] == [
        "GHSA-rr9w-vmjp-9cg9 in pillow: no longer flagged, so its entry can leave the file",
        "GHSA-2222-3333-4444 in pi-heif: no longer flagged, so its entry can leave the file",
    ]


def test_each_entry_of_the_file_covers_the_flaw_that_it_lists() -> None:
    still_flawed = FakeIndex(
        dict(STILL_FLAWED.releases)
        | {"pi-heif": LatestRelease("1.8.1", frozenset({OTHER_ADVISORY}))}
    )

    verdicts = check([ENTRY, OTHER_ENTRY], [FLAW, OTHER_FLAW], today=ADDED, index=still_flawed)

    assert [verdict.passed for verdict in verdicts] == [True, True]


def test_the_report_gives_each_flaw_with_every_identifier_and_each_package_left_unaudited() -> None:
    fixed = Flaw("pillow", FLAW.identifiers, ("13.1.0",))

    report = read_report(_report(_audited("pillow", _reported("13.1.0")), _audited("requests")))

    assert report == AuditReport((fixed,), SKIPPED)


@pytest.mark.parametrize(
    ("fix_versions", "status", "line"),
    [((), 0, PASSES), (("13.1.0",), 1, "pillow 13.1.0 fixes it")],
    ids=["excepted", "fixed"],
)
def test_the_run_gives_the_verdict_on_a_listed_flaw(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    fix_versions: tuple[str, ...],
    status: int,
    line: str,
) -> None:
    report = tmp_path / "pip-audit.json"
    report.write_text(_report(_audited("pillow", _reported(*fix_versions))), encoding="utf-8")

    result = run(_entries_file(tmp_path, ENTRY), report, today=ADDED, index=STILL_FLAWED)

    assert result == status
    assert line in capsys.readouterr().out


@pytest.mark.parametrize("excepted_flaw_first", [True, False])
def test_a_flaw_that_passes_hides_no_flaw_that_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], *, excepted_flaw_first: bool
) -> None:
    """While an entry stands, each new flaw reaches the filter beside a flaw that passes."""
    pillow = [_reported(), _unlisted("CVE-2027-1")]
    other = _audited("pi-heif", _unlisted("CVE-2027-2"))
    lines = [
        PASSES,
        "CVE-2027-1 in pillow fails: no exception lists it",
        "CVE-2027-2 in pi-heif fails: no exception lists it",
    ]
    # In the second order, the flaw that passes comes last, so neither the first verdict nor the
    # last can stand for all of them.
    text = (
        _report(_audited("pillow", *pillow), other)
        if excepted_flaw_first
        else _report(other, _audited("pillow", *reversed(pillow)))
    )
    report = tmp_path / "pip-audit.json"
    report.write_text(text, encoding="utf-8")

    result = run(_entries_file(tmp_path, ENTRY), report, today=ADDED, index=STILL_FLAWED)

    assert result == 1
    assert capsys.readouterr().out.splitlines() == [
        *(lines if excepted_flaw_first else reversed(lines)),
        *(f"skipped: {reason}" for reason in SKIPPED),
    ]


@pytest.mark.parametrize(
    "report",
    [
        pytest.param(None, id="no-report"),
        pytest.param("{}", id="no-packages"),
        pytest.param(
            _report({"name": "pillow", "version": "13.0.0", "vulnerabilities": [_reported()]}),
            id="a-package-with-neither-its-flaws-nor-a-reason",
        ),
        *(
            pytest.param(
                _report(_audited("pillow", _without(field_name, _reported()))),
                id=f"a-flaw-without-{field_name}",
            )
            for field_name in ("id", "aliases", "fix_versions")
        ),
    ],
)
def test_the_run_fails_on_a_report_that_it_cannot_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], report: str | None
) -> None:
    path = tmp_path / "pip-audit.json"
    if report is not None:
        path.write_text(report, encoding="utf-8")

    result = run(_entries_file(tmp_path, ENTRY), path, today=ADDED, index=STILL_FLAWED)

    assert result == 1
    assert "cannot read the audit or its exceptions" in capsys.readouterr().out


def test_a_report_without_flaws_passes_and_names_the_packages_left_unaudited(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tmp_path / "pip-audit.json"
    report.write_text(_report(_audited("pillow")), encoding="utf-8")

    assert run(_entries_file(tmp_path), report, today=ADDED, index=FakeIndex()) == 0
    assert capsys.readouterr().out.splitlines() == [
        "pip-audit: no known flaw",
        *(f"skipped: {reason}" for reason in SKIPPED),
    ]


def test_a_release_is_refused_while_the_file_lists_an_advisory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--release", str(_entries_file(tmp_path, ENTRY, OTHER_ENTRY))]) == 1
    assert capsys.readouterr().out == (
        "no release may carry GHSA-rr9w-vmjp-9cg9 in pillow (issue #908)\n"
        "no release may carry GHSA-2222-3333-4444 in pi-heif (issue #909)\n"
    )
    assert main(["--release", str(_entries_file(tmp_path))]) == 0
    assert main(["--release", str(tmp_path / "missing.json")]) == 1


def test_the_record_prints_each_entry_with_its_dates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--record", str(_entries_file(tmp_path, ENTRY))]) == 0
    assert capsys.readouterr().out == (
        "GHSA-rr9w-vmjp-9cg9 in pillow: excepted from 2026-12-22 until 2027-01-09, tracked in"
        " issue #908: PACHA never calls ImageMath.\n"
    )


def test_the_command_line_judges_a_report_on_the_day_of_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    yesterday = datetime.now(tz=UTC).date() - timedelta(days=1)
    lapsed = ENTRY.model_copy(update={"added": yesterday, "lapses": yesterday})
    report = tmp_path / "pip-audit.json"
    report.write_text(_report(_audited("pillow", _reported())), encoding="utf-8")

    assert main([str(_entries_file(tmp_path, lapsed)), str(report)]) == 1
    assert f"its entry lapsed on {yesterday.isoformat()}" in capsys.readouterr().out


def test_the_process_ends_with_the_status_of_the_verdict(tmp_path: Path) -> None:
    """The check and the job «sign» read only the exit status of the process."""
    result = subprocess.run(  # noqa: S603 -- the test runs the filter on a file of its own.
        [
            sys.executable,
            "-m",
            "tools.pip_audit_exceptions",
            "--release",
            str(_entries_file(tmp_path, ENTRY)),
        ],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert result.stdout.startswith("no release may carry GHSA-rr9w-vmjp-9cg9")


def test_a_command_line_without_its_two_arguments_prints_the_usage(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["audit-exceptions.json"]) == 2
    assert "Run it from the repository's root" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("answer", "release"),
    [
        (
            {
                "info": {"version": "13.0.0"},
                "vulnerabilities": [
                    {"id": OTHER_ADVISORY, "aliases": [], "withdrawn": None},
                    {"id": ADVISORY, "aliases": [CVE], "withdrawn": None},
                ],
            },
            LatestRelease("13.0.0", frozenset({OTHER_ADVISORY, ADVISORY, CVE})),
        ),
        (
            {"info": {"version": "13.1.0"}, "vulnerabilities": []},
            LatestRelease("13.1.0", frozenset()),
        ),
    ],
    ids=["flawed", "fixed"],
)
def test_pypi_describes_the_latest_release(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, object], release: LatestRelease
) -> None:
    asked: list[str] = []

    def answer_as_pypi(url: str, timeout: float) -> io.BytesIO:
        assert timeout > 0
        asked.append(url)
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr(urllib.request, "urlopen", answer_as_pypi)

    assert Pypi().latest("pillow") == release
    assert asked == ["https://pypi.org/pypi/pillow/json"]


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(TimeoutError("timed out"), id="no-connection"),
        pytest.param(http.client.IncompleteRead(b""), id="a-broken-connection"),
        pytest.param({"info": {}, "vulnerabilities": []}, id="no-version"),
        pytest.param({"info": {"version": "13.0.0"}}, id="no-list-of-flaws"),
        pytest.param(
            {"info": {"version": "13.0.0"}, "vulnerabilities": [{"id": CVE}]},
            id="a-flaw-without-its-other-identifiers",
        ),
    ],
)
def test_a_silent_or_unreadable_pypi_raises_index_unreadable(
    monkeypatch: pytest.MonkeyPatch, answer: Exception | dict[str, object]
) -> None:
    def answer_as_pypi(url: str, timeout: float) -> io.BytesIO:
        assert url
        assert timeout > 0
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr(urllib.request, "urlopen", answer_as_pypi)

    with pytest.raises(IndexUnreadableError, match="PyPI did not describe pillow"):
        Pypi().latest("pillow")


def test_the_committed_exceptions_file_reads() -> None:
    """The model refuses an entry without a reason or an issue, so reading the file checks both."""
    read_exceptions((_ROOT / "audit-exceptions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("folder", ["src/pacha/media", "src/pacha_worker"])
def test_ruff_refuses_imagemath_in_the_code_that_ships(folder: str) -> None:
    """The entry of Pillow's flaw says that Ruff refuses the import (D-1114)."""
    result = subprocess.run(  # noqa: S603 -- the test runs the locked Ruff on a text of its own.
        [sys.executable, "-m", "ruff", "check", "--stdin-filename", f"{folder}/invented.py", "-"],
        cwd=_ROOT,
        input="from PIL import Image, ImageMath\n",
        capture_output=True,
        text=True,
        check=False,
    )

    assert "TID251 `PIL.ImageMath` is banned" in result.stdout
