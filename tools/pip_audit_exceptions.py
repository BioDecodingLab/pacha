"""Let pip-audit pass a flaw of a Python package only while no fixed release exists.

pip-audit fails on every published flaw, whatever its severity. A flaw without a fixed release
would therefore keep main red with nothing to update. This filter reads pip-audit's JSON report
and lets such a flaw pass only when all three of the following hold, as the coordinator's ruling
of 22 December 2026 asks (D-1114):

1. The exceptions file beside ``uv.lock`` lists its advisory, with the package, the issue that
   tracks it and the reason in words, which says why PACHA never reaches the flaw.
2. No fixed release exists: pip-audit names none, and the package's latest release on PyPI
   still carries the flaw.
3. The day of the run lies between the entry's date and its lapse date, at most 30 days later.

Run it from the repository's root on the report of ``pip-audit --format json``::

    python -m tools.pip_audit_exceptions audit-exceptions.json build/checks/pip-audit.json

The ruling also keeps every excepted flaw out of the signed versions. The job «sign» of
``.github/workflows/installers.yml`` therefore runs the filter with ``--release``, which fails
while the exceptions file lists any advisory::

    python -m tools.pip_audit_exceptions --release audit-exceptions.json

On a branch that changes none of the audit's inputs, scripts/check.sh skips the audit and
prints only the dated record of the exceptions, one line per entry::

    python -m tools.pip_audit_exceptions --record audit-exceptions.json

The entries have the form of ``window/audit-exceptions.json``, so this filter reads them, and
prints their record, with ``tools/npm_audit_exceptions.py``.
"""

# The job «sign» runs this file with the packages of the group «release» of pyproject.toml alone,
# cryptography and pydantic, so that no other package runs beside the release key (C26 of
# D-1066). This file and the modules of tools/ that it imports may therefore import nothing else
# beyond the standard library, or the job stops at the release tag. PyPI is asked through urllib
# for that reason, although D-1051 names requests for PACHA's own calls.
import http.client
import sys
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Final, NewType, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from tools.npm_audit_exceptions import (
    RECORD_OPTION,
    ExceptedAdvisory,
    Verdict,
    entries_or_complaint,
    print_record,
    read_exceptions,
    verdict_on,
)

FlawId = NewType("FlawId", str)
"""One identifier of a flaw, such as ``CVE-2026-137940`` or ``GHSA-rr9w-vmjp-9cg9``."""

# The option that refuses a release while the exceptions file named after it lists an advisory.
RELEASE_OPTION: Final = "--release"
# Every use of the command line holds two arguments: an option and the exceptions file, or the
# exceptions file and the report.
_ARGUMENT_COUNT: Final = 2
_PYPI_TIMEOUT_SECONDS: Final = 60


class _ReportedFlaw(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    id: FlawId
    aliases: tuple[FlawId, ...]
    fix_versions: tuple[str, ...]


class _AuditedPackage(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    name: str
    vulns: tuple[_ReportedFlaw, ...]


class _SkippedPackage(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    # pip-audit gives a package that it could not look up, such as the CPU build of torch, a
    # reason in place of its version and its flaws. The reason names the package.
    skip_reason: str


class _ReportFile(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    # A package with neither its flaws nor a reason fits neither model, so the report does not
    # read and the check fails. If such a package counted as free of flaws, a pip-audit that
    # renames «vulns» would end the audit in silence.
    dependencies: tuple[_AuditedPackage | _SkippedPackage, ...]


class _ReleaseInfo(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    version: str


class _CarriedFlaw(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    id: FlawId
    aliases: tuple[FlawId, ...]


class _PypiProject(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    info: _ReleaseInfo
    vulnerabilities: tuple[_CarriedFlaw, ...]


@dataclass(frozen=True, slots=True)
class Flaw:
    """One flaw that pip-audit reports in one locked package.

    Attributes:
        package: The package, as pip-audit names it.
        identifiers: Every identifier of the flaw, such as its CVE number and its GitHub advisory.
        fix_versions: The releases that the flaw's advisory names as fixed.
    """

    package: str
    identifiers: frozenset[FlawId]
    fix_versions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AuditReport:
    """What one run of pip-audit found.

    Attributes:
        flaws: Each flaw of each package, in the report's order.
        skipped: pip-audit's reason for each package that it could not audit, which names the
            package.
    """

    flaws: tuple[Flaw, ...]
    skipped: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LatestRelease:
    """A package's latest release on PyPI.

    Attributes:
        version: The release, such as ``13.0.0``.
        flaw_identifiers: Every identifier of the flaws that PyPI lists for the release.
    """

    version: str
    flaw_identifiers: frozenset[FlawId]


class IndexUnreadableError(Exception):
    """PyPI gave no answer about a package, or one that this filter cannot read."""


class Index(Protocol):
    """The index of packages, which knows the flaws of each package's latest release."""

    def latest(self, package: str) -> LatestRelease:
        """Describe a package's latest release.

        Args:
            package: The package, such as ``pillow``.

        Returns:
            The release with its flaws.

        Raises:
            IndexUnreadableError: The index does not describe the package.
        """


class Pypi:
    """PyPI's JSON interface, the source that pip-audit also reads."""

    def latest(self, package: str) -> LatestRelease:
        """Ask PyPI for a package's latest release and the flaws that it lists for it.

        Args:
            package: The package, such as ``pillow``.

        Returns:
            The release with every identifier of its flaws.

        Raises:
            IndexUnreadableError: PyPI cannot be reached, or its answer lacks a field.
        """
        try:
            with urllib.request.urlopen(  # nosec B310 # the address is PyPI's own, over HTTPS.
                f"https://pypi.org/pypi/{package}/json", timeout=_PYPI_TIMEOUT_SECONDS
            ) as answer:
                project = _PypiProject.model_validate_json(answer.read())
        except (OSError, http.client.HTTPException, ValidationError) as error:
            msg = f"PyPI did not describe {package}: {error}"
            raise IndexUnreadableError(msg) from error
        return LatestRelease(
            version=project.info.version,
            flaw_identifiers=frozenset(
                identifier
                for flaw in project.vulnerabilities
                for identifier in (flaw.id, *flaw.aliases)
            ),
        )


def read_report(text: str) -> AuditReport:
    """Read the report of ``pip-audit --format json``.

    Args:
        text: The report.

    Returns:
        The flaws and the packages that pip-audit could not audit.

    Raises:
        ValidationError: The report lacks its dependencies or a field of a flaw, or it gives a
            package neither its flaws nor the reason why pip-audit could not audit it.
    """
    packages = _ReportFile.model_validate_json(text).dependencies
    return AuditReport(
        flaws=tuple(
            Flaw(
                package=package.name,
                identifiers=frozenset((flaw.id, *flaw.aliases)),
                fix_versions=flaw.fix_versions,
            )
            for package in packages
            if isinstance(package, _AuditedPackage)
            for flaw in package.vulns
        ),
        skipped=tuple(
            package.skip_reason for package in packages if isinstance(package, _SkippedPackage)
        ),
    )


def _why_it_fails(flaw: Flaw, entry: ExceptedAdvisory, *, today: date, index: Index) -> str | None:
    if today < entry.added:
        return f"its entry starts only on {entry.added.isoformat()}"
    if today > entry.lapses:
        return f"its entry lapsed on {entry.lapses.isoformat()}"
    if flaw.fix_versions:
        return f"{flaw.package} {', '.join(flaw.fix_versions)} fixes it"
    try:
        latest = index.latest(flaw.package)
    except IndexUnreadableError as error:
        return f"nothing tells whether a fixed release exists: {error}"
    if flaw.identifiers.isdisjoint(latest.flaw_identifiers):
        return f"the latest release, {flaw.package} {latest.version}, is free of it"
    return None


def judge(flaw: Flaw, entry: ExceptedAdvisory | None, *, today: date, index: Index) -> Verdict:
    """Decide whether one flaw passes.

    Args:
        flaw: The flaw.
        entry: The entry of the exceptions file that lists it, or None.
        today: The day of the run.
        index: The index that describes the package's latest release.

    Returns:
        Whether the flaw passes, with one line that gives the reason and the lapse date when it
        passes, or the cause when it fails.
    """
    label = f"{', '.join(sorted(flaw.identifiers))} in {flaw.package}"
    if entry is None:
        return Verdict(passed=False, line=f"{label} fails: no exception lists it")
    return verdict_on(label, entry, _why_it_fails(flaw, entry, today=today, index=index))


def check(
    entries: Sequence[ExceptedAdvisory], flaws: Sequence[Flaw], *, today: date, index: Index
) -> tuple[Verdict, ...]:
    """Judge every flaw of a report.

    Args:
        entries: The entries of the exceptions file.
        flaws: The flaws of the report.
        today: The day of the run.
        index: The index that describes each package's latest release.

    Returns:
        One verdict per flaw, then one passing verdict per entry that matches no flaw, which
        says the entry can leave the file.
    """

    def lists(entry: ExceptedAdvisory, flaw: Flaw) -> bool:
        return entry.package == flaw.package and FlawId(entry.advisory) in flaw.identifiers

    verdicts = [
        judge(
            flaw,
            next((entry for entry in entries if lists(entry, flaw)), None),
            today=today,
            index=index,
        )
        for flaw in flaws
    ]
    verdicts += [
        Verdict(
            passed=True,
            line=(
                f"{entry.advisory} in {entry.package}: no longer flagged, so its entry can"
                " leave the file"
            ),
        )
        for entry in entries
        if not any(lists(entry, flaw) for flaw in flaws)
    ]
    return tuple(verdicts)


def run(exceptions: Path, report: Path, *, today: date, index: Index) -> int:
    """Print one line per flaw and per package left unaudited, and fail on any flaw that fails.

    Args:
        exceptions: The exceptions file.
        report: The report of ``pip-audit --format json``.
        today: The day of the run.
        index: The index that describes each package's latest release.

    Returns:
        0 when every flaw passes, 1 otherwise or when a file cannot be read.
    """
    try:
        entries = read_exceptions(exceptions.read_text(encoding="utf-8"))
        audited = read_report(report.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        _print(f"cannot read the audit or its exceptions: {error}")
        return 1
    verdicts = check(entries, audited.flaws, today=today, index=index)
    if not verdicts:
        _print("pip-audit: no known flaw")
    for verdict in verdicts:
        _print(verdict.line)
    # pip-audit writes its table of skipped packages only without a report file, so these lines
    # keep a package that nobody audits in the check's log.
    for reason in audited.skipped:
        _print(f"skipped: {reason}")
    return 0 if all(verdict.passed for verdict in verdicts) else 1


def allow_release(exceptions: Path) -> int:
    """Refuse a release while the exceptions file lists any advisory.

    Args:
        exceptions: The exceptions file.

    Returns:
        0 when the file lists no advisory, 1 when it lists one or cannot be read.
    """
    entries = entries_or_complaint(exceptions)
    if entries is None:
        return 1
    for entry in entries:
        _print(f"no release may carry {entry.advisory} in {entry.package} (issue #{entry.issue})")
    return 1 if entries else 0


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the log of the check reads this output.


def main(arguments: Sequence[str]) -> int:
    """Run the filter on today's date in UTC, print the record, or judge a release.

    Args:
        arguments: The exceptions file and pip-audit's report, in this order; or ``--record``
            or ``--release`` and the exceptions file.

    Returns:
        The exit status of :func:`run`, of ``print_record`` after ``--record``, or of
        :func:`allow_release` after ``--release``.
    """
    if len(arguments) != _ARGUMENT_COUNT:
        _print(__doc__ or "")
        return 2
    first, second = arguments
    if first == RECORD_OPTION:
        return print_record(Path(second))
    if first == RELEASE_OPTION:
        return allow_release(Path(second))
    return run(Path(first), Path(second), today=datetime.now(tz=UTC).date(), index=Pypi())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
