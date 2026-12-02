<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0043: Build one installer per system on GitHub's machines

## Overview

This record fixes the installer of each system, what it carries, how every version is signed and where the installers are built. Points C46 to C51 of [D-1075](../decisions.md#repository-release-and-documents) set the installers, and [D-1104](../decisions.md#repository-release-and-documents) moves every build to GitHub's machines. The other points of [D-1075](../decisions.md#repository-release-and-documents), C43 to C45, govern the agents' work and enter no code.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C50 of [D-1075](../decisions.md#repository-release-and-documents).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| electron-builder | The tool that packs one installer per system from the window, the core and the worker ([D-1050](../decisions.md#technology-of-the-modules)). | It makes the Windows installer. |
| PyInstaller | The tool that builds the Python core and the models worker into programs that run without an installed Python ([D-1050](../decisions.md#technology-of-the-modules), C46 of [D-1075](../decisions.md#repository-release-and-documents)). | The Windows installer carries the core that PyInstaller built. |
| ad hoc signature | A free signature that macOS accepts after one approval in System Settings, without a paid certificate (C47 of [D-1075](../decisions.md#repository-release-and-documents)). | A person approves PACHA once at its first launch on a Mac. |
| AppImage | A Linux program packed as one file that runs without installation (C48 of [D-1075](../decisions.md#repository-release-and-documents)). | A Linux user downloads one file and runs it. |
| release key | PACHA's own key, which signs every version; PACHA checks it before installing (C50 of [D-1075](../decisions.md#repository-release-and-documents)). | An update installs only if its signature checks. |
| version tag | A Git tag that names a version and starts the build of its installers and its release (C24 of [D-1066](../decisions.md#rules-of-the-code), C51 of [D-1075](../decisions.md#repository-release-and-documents)). | The tag v1.0.0 builds the three installers. |

## Status

Accepted from Claude's recommendation. The project lead may reopen any point. [D-1104](../decisions.md#repository-release-and-documents), the project lead's decision, changes C51.

## Context

PACHA runs on Windows, macOS and Linux from a single code base ([D-189](../decisions.md#phase-2-requirements-september-to-november-2026)), so each version needs an installer for each system. The repository was then to stay private until the preprint ([D-1065](../decisions.md#repository-release-and-documents)); it went public on 1 December 2026 ([ADR-0044](0044-make-the-repository-public.md)).

## Decision

The following table gives the points of [D-1075](../decisions.md#repository-release-and-documents) on the installers, as [D-1104](../decisions.md#repository-release-and-documents) amends them:

| Point | Rule |
|---|---|
| C46 | Windows gets one installer per version, made by electron-builder, that needs no administrator rights and carries the core and the models worker packed by PyInstaller. |
| C47 | macOS gets a disk image for Apple Silicon and Intel with a free ad hoc signature, and its first launch needs one approval in System Settings ([D-189](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| C48 | Linux gets an AppImage ([D-189](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| C49 | The installer carries ONNX Runtime only, and PyTorch arrives as the signed training pack (S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| C50 | Every version is signed with PACHA's own release key, which PACHA checks before installing ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| C51 | A version tag builds the installers. [D-1104](../decisions.md#repository-release-and-documents) builds every installer, for Windows, macOS and Linux, on GitHub's machines, and the Windows installer no longer builds on the project lead's laptop. |

## Consequences

The paid certificates of the operating systems waited for the public repository ([D-1065](../decisions.md#repository-release-and-documents)), and the repository went public without buying one ([ADR-0044](0044-make-the-repository-public.md)). A clean machine of each system builds its installer from the same recipe at each version tag ([D-1104](../decisions.md#repository-release-and-documents)). The installers belong to Phase 6, Deployment ([D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Governance

PACHA checks the release key before it installs any version (C50, [D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). Each version tag runs the same build recipe on GitHub's machines ([D-1104](../decisions.md#repository-release-and-documents)). The project lead may reopen any point by its number.

## Notes

The points C43 to C45 of [D-1075](../decisions.md#repository-release-and-documents) set which models write and audit the documents, when the condensed documents are written, and how the coordinating chat writes. [D-1074](../decisions.md#repository-release-and-documents) sets where the updates come from ([ADR-0042](0042-uninstall-keeps-the-data-and-updates-come-from-the-cloud-folder.md)). S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) holds the training pack ([ADR-0025](0025-twelve-architecture-points-s1-to-s12.md)).
