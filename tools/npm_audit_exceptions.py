"""Let npm audit pass an advisory of the window's tools only while no fixed release exists.

``npm audit --audit-level=high`` fails on every advisory of high or critical severity, the
tools' included. An advisory without a fixed release would therefore keep main red with
nothing to update. This filter reads npm audit's JSON reports and lets such an advisory pass
only when all four of the following hold, the planner's rule of 17 November 2026 (D-1114):

1. The exceptions file beside ``window/package-lock.json`` lists it, with its package, the
   reason in words, the issue that tracks it, the date it was added or last renewed, no later
   than the run, and a lapse date at most 30 days later.
2. No fixed release exists: ``npm audit fix`` offers none, and the package's latest release
   still lies inside the advisory's range. The coordinator's ruling of 2 December 2026, which
   amends D-1114, adds a second way: no package of the lock file that requires a flagged
   install can take a fixed release. A requirer takes none when its latest release still
   requires the package and admits no fixed release. It also takes none when its own range
   admits none and every package that requires it holds it at its version. A package holds
   the one below it when its installed range admits no later release of that one. Its latest
   release must still declare a range for that one that admits no later release, or every
   package that requires the holder must hold the holder in turn. Nothing holds a package
   that no package requires, and neither the window's own package.json nor a package
   already on the chain holds anything. The second way never holds for a flagged package
   that the lock file installs under an npm alias.
3. The audit of the shipped packages alone finds no advisory of high or critical severity.
4. Its lapse date has not passed.

A fixed release lies outside the advisory's range and is later than the flagged install.

Run it from the repository's root on the reports of ``npm audit --json`` and
``npm audit --omit=dev --json``. The filter also reads the lock file beside the exceptions
file::

    python -m tools.npm_audit_exceptions window/audit-exceptions.json \
        build/checks/npm-audit.json build/checks/npm-audit-shipped.json

On a branch that changes none of the audit's inputs, scripts/check.sh skips the audit and
prints only the dated record of the exceptions, one line per entry::

    python -m tools.npm_audit_exceptions --record window/audit-exceptions.json
"""

import operator
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Final, NewType, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from tools.npm_lock import LockFile, Requirer, read_lock
from tools.npm_registry import NpmRegistry, Registry, RegistryError, RememberingRegistry

AdvisoryId = NewType("AdvisoryId", str)
"""The GitHub identifier of an advisory, such as ``GHSA-fc5q-39xc-vjpf``."""

# An exception lapses at most 30 days after its entry, so someone looks at the advisory
# again at least once a month (the planner's rule of 17 November 2026, D-1114).
MAX_LAPSE: Final = timedelta(days=30)

# The exceptions file lives beside the lock file, which names the packages that require
# each flagged install (condition 2).
LOCK_FILE_NAME: Final = "package-lock.json"

_ADVISORY_PATTERN: Final = r"^GHSA(-[23456789cfghjmpqrvwx]{4}){3}$"
# The command line names the exceptions file, the report of every package and the report
# of the shipped packages.
_ARGUMENT_COUNT: Final = 3
# The option that prints the record of the exceptions file named after it, and judges nothing;
# the command line then holds the option and the file.
RECORD_OPTION: Final = "--record"
_RECORD_ARGUMENT_COUNT: Final = 2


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
        package: The package that the advisory flags: one of npm here, one of PyPI in the file
            that tools/pip_audit_exceptions.py judges.
        reason: Why the advisory may pass, in words.
        issue: The number of the issue that tracks the advisory.
        added: The day the entry was added or last renewed.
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


class UnreadableRangeError(ValueError):
    """A version range uses a form that this filter does not read."""


@dataclass(frozen=True, slots=True)
class FixSources:
    """The two sources that tell whether a fixed release of a flagged package exists.

    Attributes:
        registry: The registry that names each package's latest release and its requirements.
        lock: The window's lock file, which names the packages that require each install.
    """

    registry: Registry
    lock: LockFile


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
# An npm alias names the registry's package and its range, such as «npm:node-gyp@^12.2.0».
_ALIAS_PREFIX: Final = "npm:"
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


def _flagged(version: str, vulnerable_range: str) -> bool:
    # An install that the filter cannot read counts as flagged, so its requirer still has to
    # show that its latest release admits no fixed release.
    try:
        return in_range(version, vulnerable_range)
    except UnreadableRangeError:
        return True


def _why_a_fixed_release_exists(advisory: Advisory, sources: FixSources) -> str | None:
    package_cause = _why_the_package_has_a_fix(advisory, sources.registry)
    if package_cause is None:
        return None
    # A fixed release that no requirer can take counts as none, the coordinator's ruling
    # of 2 December 2026 (D-1114): forcing a release outside a requirer's declared range
    # breaks the requirer, as tar 8, which changes tar's functions, would break pacote.
    requirer_cause = _why_a_requirer_can_take_a_fix(advisory, sources)
    if requirer_cause is None:
        return None
    return f"{package_cause}; {requirer_cause}"


def _why_the_package_has_a_fix(advisory: Advisory, registry: Registry) -> str | None:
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


def _why_a_requirer_can_take_a_fix(advisory: Advisory, sources: FixSources) -> str | None:
    # The lock file finds an install's requirers by the install's folder name, which an npm
    # alias sets apart from the registry's name. The requirers of an aliased install would
    # therefore go unchecked, so such an install fails the advisory.
    aliased = sources.lock.aliases_of(advisory.package)
    if aliased:
        return (
            f"the lock file installs {advisory.package} under an alias in {aliased[0]},"
            " whose requirers the filter does not read"
        )
    requirers = sources.lock.requirers(
        advisory.package, lambda version: _flagged(version, advisory.vulnerable_range)
    )
    # With no requirer, «every requirer» would hold for nothing, so the advisory fails.
    if not requirers:
        return f"the lock file names no package that requires a flagged {advisory.package}"
    for requirer in requirers:
        cause = _why_this_requirer_can_take_a_fix(advisory, requirer, sources)
        if cause is not None:
            return cause
    return None


def _why_this_requirer_can_take_a_fix(
    advisory: Advisory, requirer: Requirer, sources: FixSources
) -> str | None:
    if requirer.owned_by_the_window:
        manifest = f"{requirer.folder}/package.json" if requirer.folder else "package.json"
        return f"the window's {manifest} requires {advisory.package}, so change its range"
    registry = sources.registry
    try:
        latest = registry.latest_requirements(requirer.package)
        declared = latest.ranges.get(advisory.package, ())
        fixed = [
            (version_range, release)
            for version_range in declared
            for release in _fixed_releases(
                advisory, requirer, registry.releases_within(advisory.package, version_range)
            )
        ]
    except (RegistryError, UnreadableRangeError) as error:
        return str(error)
    if declared and not fixed:
        return None
    if not declared:
        cause = (
            f"{requirer.package} {latest.version} no longer requires {advisory.package},"
            f" so update {requirer.package}"
        )
    else:
        version_range, release = fixed[0]
        cause = (
            f"{requirer.package} {latest.version} accepts {advisory.package} {version_range},"
            f" which admits the fixed release {release}, so update {requirer.package}"
        )
    return _why_the_requirer_can_move(advisory, requirer, sources, cause)


def _why_the_requirer_can_move(
    advisory: Advisory, requirer: Requirer, sources: FixSources, cause: str
) -> str | None:
    # The requirer's latest release takes the fix, yet its install may be unable to reach that
    # release. The coordinator's ruling of 2 December 2026 (D-1114) counts a fixed release that
    # no requirer can take as none, because forcing a package outside a declared range breaks
    # the package that declares it, and the same holds one step up. On 15 December 2026,
    # node-gyp 13.2.0 accepted tar 8, but the latest @electron/rebuild accepted only node-gyp
    # 12, so node-gyp 12 kept tar 7. The fix therefore counts where the requirer's own range
    # admits it, or where any chain of packages above the requirer lets it move.
    entry = sources.lock.packages[requirer.folder]
    try:
        for version_range in entry.ranges_for(advisory.package):
            releases = sources.registry.releases_within(advisory.package, version_range)
            fixed = _fixed_releases(advisory, requirer, releases)
            if fixed:
                return (
                    f"{requirer.package} {entry.version} accepts {advisory.package}"
                    f" {version_range}, which admits the fixed release {fixed[0]},"
                    f" so update {advisory.package}"
                )
        if _held_back(requirer, sources, frozenset()):
            return None
    except (RegistryError, UnreadableRangeError) as error:
        return f"{cause}; {error}"
    return cause


def _held_back(requirer: Requirer, sources: FixSources, climbed: frozenset[str]) -> bool:
    # A requirer is held back when every package that requires it keeps it at its version.
    # A requirer that nothing requires has no holder, and «every holder» would hold for
    # nothing, so it counts as free to move, as an advisory without requirers fails.
    holders = sources.lock.requirers_of(requirer.folder)
    climbed_here = climbed | {requirer.folder}
    return bool(holders) and all(
        _holds(holder, requirer, sources, climbed_here) for holder in holders
    )


def _holds(holder: Requirer, held: Requirer, sources: FixSources, climbed: frozenset[str]) -> bool:
    # The window can change its own range, so it holds nothing back.
    if holder.owned_by_the_window:
        return False
    # A chain that comes back to a package already on it proves nothing, so it counts as free
    # to move, and the advisory fails rather than passes.
    if holder.folder in climbed:
        return False
    # The holder declares the held package under the name of the held package's folder, which
    # an npm alias sets apart from the registry's name. The held package's version sits in
    # holder.installed.
    name = held.declared_as
    installed_ranges = sources.lock.packages[holder.folder].ranges_for(name)
    if _admits_a_later_release(held.package, holder.installed, installed_ranges, sources):
        return False
    latest = sources.registry.latest_requirements(holder.package)
    declared = latest.ranges.get(name, ())
    if declared and not _admits_a_later_release(held.package, holder.installed, declared, sources):
        return True
    # The holder's latest release drops the package or admits a later release of it, so the
    # holder holds the package back only while its own holders keep the holder where it is.
    return _held_back(holder, sources, climbed)


def _admits_a_later_release(
    package: str, installed: str, ranges: Sequence[str], sources: FixSources
) -> bool:
    # Above the requirer, the climb counts every later release as one that could take the fix,
    # so a doubtful step fails the advisory rather than lets it pass.
    return any(
        _version(release) > _version(installed)
        for version_range in ranges
        for release in sources.registry.releases_within(
            package, _unaliased_range(package, version_range)
        )
    )


def _unaliased_range(package: str, declared_range: str) -> str:
    # A package installed under another name carries an npm alias as its range, such as
    # «"gyp": "npm:node-gyp@>=12.2.0"», and only the part after the registry's name admits
    # releases. An alias without a range, or one that names another package, proves no hold,
    # so it raises and the advisory fails.
    if not declared_range.startswith(_ALIAS_PREFIX):
        return declared_range
    named = f"{_ALIAS_PREFIX}{package}@"
    if not declared_range.startswith(named) or declared_range == named:
        msg = f"cannot read the alias {declared_range!r} of {package}"
        raise UnreadableRangeError(msg)
    return declared_range.removeprefix(named)


def _fixed_releases(advisory: Advisory, requirer: Requirer, releases: Sequence[str]) -> list[str]:
    # Only a later release fixes an install. A release below the range, such as tar 7.5.21
    # for a range that starts at 7.5.22, is a downgrade, and an advisory names only later
    # releases as its fix.
    installed = _version(requirer.installed)
    return [
        release
        for release in releases
        if _version(release) > installed and not in_range(release, advisory.vulnerable_range)
    ]


def verdict_on(label: str, entry: ExceptedAdvisory, cause: str | None) -> Verdict:
    """Give the verdict on an advisory that the exceptions file lists.

    Args:
        label: The advisory and its package, as the check's log names them.
        entry: The advisory's entry in the exceptions file.
        cause: Why the advisory fails although the file lists it, or None when it passes.

    Returns:
        The cause when the advisory fails, or its lapse date, issue and reason when it passes.
    """
    if cause is not None:
        return Verdict(passed=False, line=f"{label} fails: {cause}")
    return Verdict(
        passed=True,
        line=(
            f"{label} passes until {entry.lapses.isoformat()}, tracked in issue"
            f" #{entry.issue}: {entry.reason}"
        ),
    )


def _why_it_fails(
    advisory: Advisory,
    entry: ExceptedAdvisory,
    *,
    shipped_pass: bool,
    today: date,
    sources: FixSources,
) -> str | None:
    if not shipped_pass:
        return "the shipped packages fail the audit, so no exception applies"
    # An entry dated after the run, such as one with a wrong year, would pass for longer
    # than the 30 days that its lapse date allows.
    if entry.added > today:
        return f"its entry's date, {entry.added.isoformat()}, lies after today"
    if today > entry.lapses:
        return f"its exception lapsed after {entry.lapses.isoformat()}"
    return _why_a_fixed_release_exists(advisory, sources)


def judge(
    advisory: Advisory,
    entry: ExceptedAdvisory | None,
    *,
    shipped_pass: bool,
    today: date,
    sources: FixSources,
) -> Verdict:
    """Decide whether one advisory of high or critical severity passes.

    Args:
        advisory: The advisory, as the audit of every package reports it.
        entry: Its entry in the exceptions file, or None when the file lists none.
        shipped_pass: True when the audit of the shipped packages alone passes.
        today: The day of the run, which the lapse date is compared with.
        sources: The registry and the lock file, which tell whether a fixed release exists.

    Returns:
        Whether the advisory passes, with one line that gives the reason and the lapse date
        when it passes, or the cause when it fails.
    """
    label = f"{advisory.advisory} in {advisory.package} ({advisory.severity.value})"
    if entry is None:
        return Verdict(passed=False, line=f"{label} fails: no exception lists it: {advisory.title}")
    cause = _why_it_fails(advisory, entry, shipped_pass=shipped_pass, today=today, sources=sources)
    return verdict_on(label, entry, cause)


def check(
    entries: Sequence[ExceptedAdvisory],
    advisories: Sequence[Advisory],
    shipped: Sequence[Advisory],
    *,
    today: date,
    sources: FixSources,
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
        sources: The registry and the lock file, which tell whether a fixed release exists.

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
            sources=sources,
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
        exceptions: The exceptions file, beside the window's lock file, which the filter
            also reads.
        report: The JSON report of ``npm audit --json``.
        shipped_report: The JSON report of ``npm audit --omit=dev --json``.
        today: The day of the run.
        registry: The registry that describes each package's releases.

    Returns:
        0 when every such advisory passes, 1 otherwise or when a file cannot be read.
    """
    try:
        entries = read_exceptions(exceptions.read_text(encoding="utf-8"))
        lock = read_lock((exceptions.parent / LOCK_FILE_NAME).read_text(encoding="utf-8"))
        advisories = read_advisories(report.read_text(encoding="utf-8"))
        shipped = read_advisories(shipped_report.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        _print(f"cannot read the audit, its exceptions or the lock file: {error}")
        return 1
    sources = FixSources(registry=registry, lock=lock)
    verdicts = check(entries, advisories, shipped, today=today, sources=sources)
    if not verdicts:
        _print("npm audit: no advisory of high or critical severity")
    for verdict in verdicts:
        _print(verdict.line)
    return 0 if all(verdict.passed for verdict in verdicts) else 1


def record_line(entry: ExceptedAdvisory) -> str:
    """Give the line of the record that states one entry with its dates.

    Args:
        entry: One entry of the exceptions file.

    Returns:
        The advisory and its package, the day the entry was added or last renewed, its lapse
        date, its issue and its reason.
    """
    return (
        f"{entry.advisory} in {entry.package}: excepted from {entry.added.isoformat()}"
        f" until {entry.lapses.isoformat()}, tracked in issue #{entry.issue}: {entry.reason}"
    )


def entries_or_complaint(exceptions: Path) -> tuple[ExceptedAdvisory, ...] | None:
    """Read the exceptions file, or print why it cannot be read.

    Args:
        exceptions: The exceptions file.

    Returns:
        The entries, or None after the complaint.
    """
    try:
        return read_exceptions(exceptions.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        _print(f"cannot read the exceptions file: {error}")
        return None


def print_record(exceptions: Path) -> int:
    """Print the dated record of the exceptions file, one line per entry, without an audit.

    The coding rules ask every run of the checks to print this record, the run that skips
    the audit included (CODING_RULES §2).

    Args:
        exceptions: The exceptions file.

    Returns:
        0 when the file reads, 1 otherwise.
    """
    entries = entries_or_complaint(exceptions)
    if entries is None:
        return 1
    if not entries:
        _print("the exceptions file lists no advisory")
    for entry in entries:
        _print(record_line(entry))
    return 0


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the log of the check reads this output.


def main(arguments: Sequence[str]) -> int:
    """Run the filter on today's date in UTC, or print the record of the exceptions file.

    The filter asks npm as the registry, once per question.

    Args:
        arguments: The exceptions file, the report of every package and the report of the
            shipped packages, in this order; or ``--record`` and the exceptions file.

    Returns:
        The exit status of :func:`run`, or of :func:`print_record` after ``--record``.
    """
    if len(arguments) == _RECORD_ARGUMENT_COUNT and arguments[0] == RECORD_OPTION:
        return print_record(Path(arguments[1]))
    if len(arguments) != _ARGUMENT_COUNT:
        _print(__doc__ or "")
        return 2
    exceptions, report, shipped_report = (Path(argument) for argument in arguments)
    return run(
        exceptions,
        report,
        shipped_report,
        today=datetime.now(tz=UTC).date(),
        registry=RememberingRegistry(NpmRegistry(exceptions.parent)),
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
