"""Let npm audit pass an advisory of the window's tools only while no fixed release exists.

``npm audit --audit-level=high`` fails on every advisory of high or critical severity, the
tools' included. An advisory without a fixed release would therefore keep main red with
nothing to update. This filter reads npm audit's JSON reports and lets such an advisory pass
only when all four of the following hold, the planner's rule of 17 November 2026 (D-1114):

1. The exceptions file beside ``window/package-lock.json`` lists it, with its package, the
   reason in words, the issue that tracks it, the date it was added, no later than the run,
   and a lapse date at most 30 days later.
2. No fixed release exists: ``npm audit fix`` offers none, and the package's latest release
   still lies inside the advisory's range.
3. The audit of the shipped packages alone finds no advisory of high or critical severity.
4. Its lapse date has not passed.

Run it from the repository's root on the reports of ``npm audit --json`` and
``npm audit --omit=dev --json``::

    python -m tools.npm_audit_exceptions window/audit-exceptions.json \
        build/checks/npm-audit.json build/checks/npm-audit-shipped.json
"""

import operator
import re
import shutil
import subprocess  # nosec B404 # the filter asks npm for a package's latest release.
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Final, NewType, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

AdvisoryId = NewType("AdvisoryId", str)
"""The GitHub identifier of an advisory, such as ``GHSA-fc5q-39xc-vjpf``."""

# An exception lapses at most 30 days after its entry, so someone looks at the advisory
# again at least once a month (the planner's rule of 17 November 2026, D-1114).
MAX_LAPSE: Final = timedelta(days=30)

_ADVISORY_PATTERN: Final = r"^GHSA(-[23456789cfghjmpqrvwx]{4}){3}$"
_NPM_TIMEOUT_SECONDS: Final = 120
# The command line names the exceptions file, the report of every package and the report
# of the shipped packages.
_ARGUMENT_COUNT: Final = 3


class Severity(Enum):
    """The severity that an advisory carries, as npm audit writes it."""

    INFO = "info"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


# The severities that fail ``npm audit --audit-level=high``, the gate of the test strategy.
FAILING_SEVERITIES: Final = frozenset({Severity.HIGH, Severity.CRITICAL})


class ExceptedAdvisory(BaseModel):
    """One advisory that the exceptions file lets pass while the other conditions hold.

    The constructor rejects a lapse date before the entry's date or more than 30 days after
    it, so no entry can pass for longer than the rule allows.

    Attributes:
        advisory: The advisory's GitHub identifier.
        package: The npm package that the advisory flags.
        reason: Why the advisory may pass, in words.
        issue: The number of the issue that tracks the advisory.
        added: The day the entry was added.
        lapses: The last day on which the entry lets the advisory pass.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    advisory: AdvisoryId = Field(pattern=_ADVISORY_PATTERN)
    package: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    issue: int = Field(gt=0)
    added: date
    lapses: date

    @model_validator(mode="after")
    def _lapses_within_the_limit(self) -> Self:
        if not self.added <= self.lapses <= self.added + MAX_LAPSE:
            msg = (
                f"{self.advisory}: the lapse date {self.lapses} must fall on or after"
                f" {self.added} and at most {MAX_LAPSE.days} days later"
            )
            raise ValueError(msg)
        return self


class _ExceptionsFile(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    exceptions: tuple[ExceptedAdvisory, ...]

    @model_validator(mode="after")
    def _one_entry_per_advisory(self) -> Self:
        keys = [(entry.advisory, entry.package) for entry in self.exceptions]
        if len(set(keys)) != len(keys):
            msg = "an advisory of one package appears twice"
            raise ValueError(msg)
        return self


class _ReportedAdvisory(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    dependency: str
    title: str
    url: str
    severity: Severity
    vulnerable_range: str = Field(alias="range")


class _Fix(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    name: str
    version: str


class _Vulnerability(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    severity: Severity
    # npm lists an advisory as an object and a flagged dependency by its package's name.
    via: tuple[_ReportedAdvisory | str, ...]
    fix_available: bool | _Fix = Field(alias="fixAvailable")


class _AuditReport(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    vulnerabilities: dict[str, _Vulnerability]


@dataclass(frozen=True, slots=True)
class Advisory:
    """One advisory that npm audit reports against one package.

    Attributes:
        advisory: The advisory's GitHub identifier.
        package: The npm package whose versions it flags.
        title: The advisory's title.
        severity: The advisory's severity.
        vulnerable_range: The flagged versions, written as npm writes a range, such as
            ``<=4.0.7``.
        fix_offered: True when ``npm audit fix`` can install a fixed release within the
            ranges that the packages declare.
    """

    advisory: AdvisoryId
    package: str
    title: str
    severity: Severity
    vulnerable_range: str
    fix_offered: bool


@dataclass(frozen=True, slots=True)
class Verdict:
    """The result of one advisory's check.

    Attributes:
        passed: True when the advisory passes.
        line: One line for the check's log.
    """

    passed: bool
    line: str


class RegistryError(Exception):
    """The registry did not name a package's latest release."""


class UnreadableRangeError(ValueError):
    """A version range uses a form that this filter does not read."""


class Registry(Protocol):
    """The npm registry, which names the latest release of a package (C12 of D-1066)."""

    def latest_release(self, package: str) -> str:
        """Name the version that the package's «latest» tag points to.

        Args:
            package: The npm package, such as ``picomatch``.

        Returns:
            The version, such as ``4.0.7``.

        Raises:
            RegistryError: The registry did not answer with a version.
        """


@dataclass(frozen=True, slots=True)
class NpmRegistry:
    """The registry as ``npm view`` reads it from the window's folder, with its settings.

    Attributes:
        folder: The window's folder, which holds its package.json.
    """

    folder: Path

    def latest_release(self, package: str) -> str:
        """Name the version that the package's «latest» tag points to.

        Args:
            package: The npm package, such as ``picomatch``.

        Returns:
            The version, such as ``4.0.7``.

        Raises:
            RegistryError: npm is missing, fails or prints no version.
        """
        npm = shutil.which("npm")
        if npm is None:
            msg = "npm is not on the PATH"
            raise RegistryError(msg)
        try:
            result = subprocess.run(  # noqa: S603 -- the command is npm's own, with no shell.
                [npm, "view", package, "version"],  # nosec B603 # npm's own command, no shell.
                cwd=self.folder,
                capture_output=True,
                text=True,
                check=False,
                timeout=_NPM_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as error:
            msg = f"npm view {package} gave no answer within {_NPM_TIMEOUT_SECONDS} s"
            raise RegistryError(msg) from error
        version = result.stdout.strip()
        if result.returncode != 0 or not version:
            msg = f"npm view {package} named no release: {result.stderr.strip()}"
            raise RegistryError(msg)
        return version


def read_exceptions(text: str) -> tuple[ExceptedAdvisory, ...]:
    """Read the entries of the exceptions file.

    Args:
        text: The file's JSON, an object whose ``exceptions`` list holds the entries.

    Returns:
        The entries, in the file's order.

    Raises:
        ValidationError: An entry lacks a field, breaks the 30-day limit or repeats another.
    """
    return _ExceptionsFile.model_validate_json(text).exceptions


def read_advisories(text: str) -> tuple[Advisory, ...]:
    """Read every advisory from the JSON report of ``npm audit --json``.

    npm lists each package that an advisory reaches, with the advisory object under the
    flagged package itself and only the package's name under the packages that depend on
    it. The advisory objects therefore name every advisory once per flagged package.

    Args:
        text: The report.

    Returns:
        Each advisory once per package, ordered by identifier and package.

    Raises:
        ValidationError: The report lacks its vulnerabilities, as when npm audit fails.
    """
    report = _AuditReport.model_validate_json(text)
    found: dict[tuple[str, str], Advisory] = {}
    for vulnerability in report.vulnerabilities.values():
        for via in vulnerability.via:
            if isinstance(via, str):
                continue
            identifier = AdvisoryId(via.url.rstrip("/").rsplit("/", 1)[-1])
            flagged = report.vulnerabilities.get(via.dependency)
            found[(identifier, via.dependency)] = Advisory(
                advisory=identifier,
                package=via.dependency,
                title=via.title,
                severity=via.severity,
                vulnerable_range=via.vulnerable_range,
                fix_offered=flagged is not None and flagged.fix_available is True,
            )
    return tuple(found[key] for key in sorted(found))


def fails_the_audit(advisories: Sequence[Advisory]) -> bool:
    """Tell whether ``npm audit --audit-level=high`` fails on these advisories.

    npm gives each flagged package the highest severity among the advisories that reach
    it, and every advisory reaches its own package. A package of high severity therefore
    exists exactly when an advisory of high or critical severity does.

    Args:
        advisories: The advisories of one report.

    Returns:
        True when any advisory is of high or critical severity.
    """
    return any(advisory.severity in FAILING_SEVERITIES for advisory in advisories)


_Version = tuple[int, int, int]

_VERSION: Final = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
_COMPARATOR: Final = re.compile(r"(<=|>=|<|>|=)?(v?\d+\.\d+\.\d+)")
_COMPARISONS: Final[Mapping[str, Callable[[_Version, _Version], bool]]] = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "=": operator.eq,
    "": operator.eq,
}


def _version(text: str) -> _Version:
    match = _VERSION.fullmatch(text)
    if match is None:
        msg = f"cannot read the version {text!r}"
        raise UnreadableRangeError(msg)
    return int(match[1]), int(match[2]), int(match[3])


def _comparator(term: str) -> tuple[Callable[[_Version, _Version], bool], _Version]:
    match = _COMPARATOR.fullmatch(term)
    if match is None:
        msg = f"cannot read the range term {term!r}"
        raise UnreadableRangeError(msg)
    return _COMPARISONS[match[1] or ""], _version(match[2])


def _comparators(alternative: str) -> list[tuple[Callable[[_Version, _Version], bool], _Version]]:
    terms = alternative.split()
    # An alternative without terms would match every version, so an empty range or a
    # trailing «||» would let an advisory pass. Only «*» may match every version.
    if not terms:
        msg = f"cannot read an alternative without terms in {alternative!r}"
        raise UnreadableRangeError(msg)
    return [_comparator(term) for term in terms if term != "*"]


def in_range(version: str, vulnerable_range: str) -> bool:
    """Tell whether a release lies inside an advisory's range.

    Advisories write a range as comparators such as ``>=9.0.0 <=14.0.1``, all of which must
    hold, with alternatives joined by ``||``; ``*`` matches every version. Any other form,
    such as a prerelease, a caret, a hyphen range or an alternative without terms, raises.
    The advisory then fails, since a range that the filter cannot read must never let it
    pass.

    Args:
        version: A release, such as ``4.0.7``.
        vulnerable_range: The advisory's range, such as ``<=4.0.7``.

    Returns:
        True when the release lies inside the range.

    Raises:
        UnreadableRangeError: The version or the range uses another form.
    """
    release = _version(version.strip())
    # Every term is read before any is compared, so an unreadable term raises even where
    # an earlier term would already decide.
    alternatives = [_comparators(alternative) for alternative in vulnerable_range.split("||")]
    return any(
        all(compare(release, bound) for compare, bound in comparators)
        for comparators in alternatives
    )


def _why_a_fixed_release_exists(advisory: Advisory, registry: Registry) -> str | None:
    # npm's own field does not settle this alone. For picomatch's advisory, npm offers a
    # downgrade by two major versions as a fix: vite 6.2.7 on one run, vitest 3.1.4 on
    # another. Neither removes picomatch. vite 6.2.7 drops it, yet vitest 5.1.0 still
    # requires it, and vitest 3.1.4 installs it through tinyglobby. The registry's latest
    # release decides instead, so the entry stops passing on the day a fixed release appears.
    if advisory.fix_offered:
        return "npm audit fix can install a fixed release, so install it"
    try:
        latest = registry.latest_release(advisory.package)
        still_flagged = in_range(latest, advisory.vulnerable_range)
    except (RegistryError, UnreadableRangeError) as error:
        return str(error)
    if not still_flagged:
        return (
            f"the latest release, {latest}, lies outside {advisory.vulnerable_range},"
            " so update the package"
        )
    return None


def _why_it_fails(
    advisory: Advisory,
    entry: ExceptedAdvisory,
    *,
    shipped_pass: bool,
    today: date,
    registry: Registry,
) -> str | None:
    if not shipped_pass:
        return "the shipped packages fail the audit, so no exception applies"
    # An entry dated after the run, such as one with a wrong year, would pass for longer
    # than the 30 days that its lapse date allows.
    if entry.added > today:
        return f"its entry's date, {entry.added.isoformat()}, lies after today"
    if today > entry.lapses:
        return f"its exception lapsed after {entry.lapses.isoformat()}"
    return _why_a_fixed_release_exists(advisory, registry)


def judge(
    advisory: Advisory,
    entry: ExceptedAdvisory | None,
    *,
    shipped_pass: bool,
    today: date,
    registry: Registry,
) -> Verdict:
    """Decide whether one advisory of high or critical severity passes.

    Args:
        advisory: The advisory, as the audit of every package reports it.
        entry: Its entry in the exceptions file, or None when the file lists none.
        shipped_pass: True when the audit of the shipped packages alone passes.
        today: The day of the run, which the lapse date is compared with.
        registry: The registry that names the package's latest release.

    Returns:
        Whether the advisory passes, with one line that gives the reason and the lapse date
        when it passes, or the cause when it fails.
    """
    label = f"{advisory.advisory} in {advisory.package} ({advisory.severity.value})"
    if entry is None:
        return Verdict(passed=False, line=f"{label} fails: no exception lists it: {advisory.title}")
    cause = _why_it_fails(
        advisory, entry, shipped_pass=shipped_pass, today=today, registry=registry
    )
    if cause is not None:
        return Verdict(passed=False, line=f"{label} fails: {cause}")
    return Verdict(
        passed=True,
        line=(
            f"{label} passes until {entry.lapses.isoformat()}, tracked in issue"
            f" #{entry.issue}: {entry.reason}"
        ),
    )


def check(
    entries: Sequence[ExceptedAdvisory],
    advisories: Sequence[Advisory],
    shipped: Sequence[Advisory],
    *,
    today: date,
    registry: Registry,
) -> tuple[Verdict, ...]:
    """Judge every advisory of high or critical severity in the audit of every package.

    A package that npm flags only through an excepted advisory, such as vite through
    picomatch, needs no verdict of its own: npm's report names the advisory under the
    flagged package, and the verdict of that advisory covers each package that it reaches.

    Args:
        entries: The entries of the exceptions file.
        advisories: The advisories of the audit of every package.
        shipped: The advisories of the audit of the shipped packages alone.
        today: The day of the run.
        registry: The registry that names each package's latest release.

    Returns:
        One verdict per advisory of high or critical severity, then one passing verdict per
        entry that no such advisory matches, which says the entry can leave the file.
    """
    by_key = {(entry.advisory, entry.package): entry for entry in entries}
    shipped_pass = not fails_the_audit(shipped)
    failing = [advisory for advisory in advisories if advisory.severity in FAILING_SEVERITIES]
    verdicts = [
        judge(
            advisory,
            by_key.get((advisory.advisory, advisory.package)),
            shipped_pass=shipped_pass,
            today=today,
            registry=registry,
        )
        for advisory in failing
    ]
    flagged = {(advisory.advisory, advisory.package) for advisory in failing}
    verdicts += [
        Verdict(
            passed=True,
            line=f"{key[0]} in {key[1]}: no longer flagged, so its entry can leave the file",
        )
        for key in by_key
        if key not in flagged
    ]
    return tuple(verdicts)


def run(
    exceptions: Path,
    report: Path,
    shipped_report: Path,
    *,
    today: date,
    registry: Registry,
) -> int:
    """Print one line per advisory of high or critical severity and fail on any that fails.

    Args:
        exceptions: The exceptions file.
        report: The JSON report of ``npm audit --json``.
        shipped_report: The JSON report of ``npm audit --omit=dev --json``.
        today: The day of the run.
        registry: The registry that names each package's latest release.

    Returns:
        0 when every such advisory passes, 1 otherwise or when a file cannot be read.
    """
    try:
        entries = read_exceptions(exceptions.read_text(encoding="utf-8"))
        advisories = read_advisories(report.read_text(encoding="utf-8"))
        shipped = read_advisories(shipped_report.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        _print(f"cannot read the audit or its exceptions: {error}")
        return 1
    verdicts = check(entries, advisories, shipped, today=today, registry=registry)
    if not verdicts:
        _print("npm audit: no advisory of high or critical severity")
    for verdict in verdicts:
        _print(verdict.line)
    return 0 if all(verdict.passed for verdict in verdicts) else 1


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the log of the check reads this output.


def main(arguments: Sequence[str]) -> int:
    """Run the filter on today's date in UTC, with npm as the registry.

    Args:
        arguments: The exceptions file, the report of every package and the report of the
            shipped packages, in this order.

    Returns:
        The exit status of :func:`run`.
    """
    if len(arguments) != _ARGUMENT_COUNT:
        _print(__doc__ or "")
        return 2
    exceptions, report, shipped_report = (Path(argument) for argument in arguments)
    return run(
        exceptions,
        report,
        shipped_report,
        today=datetime.now(tz=UTC).date(),
        registry=NpmRegistry(exceptions.parent),
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
