<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0028: Keep the repository private until the preprint is out (superseded by ADR-0044)

## Overview

This record kept PACHA's repository private until its preprint was out, and said what that cost and what had to happen before it went public. [D-1065](../decisions.md#repository-release-and-documents) set it. The project lead made the repository public on 1 December 2026, before the preprint ([ADR-0044](0044-make-the-repository-public.md)). The record stays as history, and code must not cite it as current.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| preprint | The paper on PACHA that its authors publish; the repository goes public after it is out ([D-1065](../decisions.md#repository-release-and-documents)). | The switch to public waits for the paper. |
| macOS tests | The tests that run on macOS in CI, within the free minutes of GitHub's plan ([D-1065](../decisions.md#repository-release-and-documents)). | They run a few times a week. |
| unsigned installer | An installer without an operating-system certificate; Windows warns before installing it ([D-1065](../decisions.md#repository-release-and-documents), [D-1075](../decisions.md#repository-release-and-documents)). | Until the preprint, Windows warns before it installs PACHA. |
| release key | PACHA's own key, which signs every version; PACHA checks it before installing (C50 of [D-1075](../decisions.md#repository-release-and-documents)). | An update installs only if its signature checks. |
| SignPath Foundation | The foundation that signs the installers of released open-source projects for free, when their builds can be checked against their source ([D-1065](../decisions.md#repository-release-and-documents)). | Its free signing waits until PACHA's repository is public. |

## Status

Accepted. This decision replaces option 2 of the second coding round. Superseded by the project lead's [decision of 1 December 2026](../decisions.md#repository-release-and-documents) ([ADR-0044](0044-make-the-repository-public.md)).

## Context

Two things wait for a public repository: GitHub's free machines for public repositories and the free signing of open-source installers by the SignPath Foundation. Claude had recommended going public at the first release delivered to the organisation. The project lead decided that the repository goes public only after the preprint.

## Decision

The repository stays private until PACHA's preprint is out, and only then goes public. Until then, the tests on macOS run within the free minutes of GitHub's plan, a few times a week rather than on every change, and PACHA's installers stay unsigned, so Windows warns before installing them. Before the repository goes public, the owner of PACHA's rights, which [D-282](../decisions.md#product-and-documents) left open, must be named, since the copyright line depends on it.

## Consequences

A private repository on the free plan gets 12 US dollars of build time a month, about 190 minutes on macOS, where the project lead cannot test PACHA himself. The SignPath Foundation signs only a released project whose builds can be checked against its source, so the free signing waits for the public repository. Since nothing private enters the repository (C22 of [D-1066](../decisions.md#rules-of-the-code)), going public needs no cleanup of its history.

## Governance

The project lead decided it. The project lead's [decision of 1 December 2026](../decisions.md#repository-release-and-documents) replaced it, so no code follows it ([ADR-0044](0044-make-the-repository-public.md)). The record stays as history.

## Notes

[D-1104](../decisions.md#repository-release-and-documents) later moved every installer build to GitHub's machines, so the Windows installer no longer builds on the project lead's laptop ([ADR-0043](0043-one-installer-per-system-built-on-github.md)). [D-1074](../decisions.md#repository-release-and-documents) settles how the organisation receives updates while the repository is private ([ADR-0042](0042-uninstall-keeps-the-data-and-updates-come-from-the-cloud-folder.md)).
