<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0042: Keep the data on uninstall and take updates from the cloud folder

## Overview

This record says what uninstalling PACHA removes, how a person erases PACHA's data from a computer, and where PACHA takes its updates until the preprint. [D-1074](../decisions.md#repository-release-and-documents) sets the three rules. The release key of C50 of [D-1075](../decisions.md#repository-release-and-documents) checks every update.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Cn of a decision: a numbered point inside that decision, such as C50 of [D-1075](../decisions.md#repository-release-and-documents).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| waiting record | A record that this computer wrote and has not yet sent to the cloud store. | An answer saved offline waits until the next synchronisation. |
| update source | The place from which PACHA reads its new versions and checks them against its release key ([D-1074](../decisions.md#repository-release-and-documents), C50 of [D-1075](../decisions.md#repository-release-and-documents)). | Until the preprint, the source is a folder of releases in the organisation's cloud folder. |
| release key | PACHA's own key, which signs every version; PACHA checks it before installing (C50 of [D-1075](../decisions.md#repository-release-and-documents)). | An update installs only if its signature checks. |
| preprint | The paper on PACHA that its authors publish. The repository went public before it, on 1 December 2026 ([ADR-0044](0044-make-the-repository-public.md)). | The updates move to GitHub after the preprint. |

## Status

Accepted. The project lead made this decision, options 1 and 2 of the fifth coding round, as Claude recommended.

## Context

A person may uninstall PACHA to reinstall it, or to leave a computer for good. PACHA updates itself ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)), and the repository stays private until the preprint ([D-1065](../decisions.md#repository-release-and-documents)), so GitHub cannot yet serve the releases.

## Decision

PACHA follows the following three rules:

- Uninstalling PACHA removes only the program and keeps its data on the computer, so a reinstall continues with the same key and sends any records still waiting.
- On every system, PACHA has a command, «Borrar los datos de PACHA de este equipo», that sends the waiting records and then erases its data. The Windows uninstaller offers the same as an unticked box.
- While the repository is private, PACHA takes its updates from a folder of releases in the organisation's own cloud folder, which it already reads. After the preprint, the updates move to GitHub.

## Consequences

No uninstall ever touches the organisation's cloud folders. The self-updating of [D-592](../decisions.md#phase-2-requirements-september-to-november-2026) works from the first release, without a release on GitHub. The code became public on 1 December 2026, and the releases stay in the cloud folder until the preprint ([ADR-0044](0044-make-the-repository-public.md)). Reading the releases from the cloud folder takes a small update source of PACHA's own, checked against PACHA's release key (C50 of [D-1075](../decisions.md#repository-release-and-documents)).

## Governance

The update source installs a version only after its signature checks against the release key (C50 of [D-1075](../decisions.md#repository-release-and-documents), [D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). The erase command sends the waiting records before it erases anything. The project lead made the decision.

## Notes

[D-1075](../decisions.md#repository-release-and-documents) sets the installers of each system ([ADR-0043](0043-one-installer-per-system-built-on-github.md)). [D-1065](../decisions.md#repository-release-and-documents) kept the repository private until the preprint ([ADR-0028](0028-private-repository-until-the-preprint-superseded.md)). The project lead made it public on 1 December 2026, before the preprint, and changed no update source, so the cloud folder serves until the preprint ([ADR-0044](0044-make-the-repository-public.md)).
