<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0044: Make the repository public, with rulesets that bind every account

## Overview

This record makes PACHA's repository public from 1 December 2026, before the preprint, and supersedes [ADR-0028](0028-private-repository-until-the-preprint-superseded.md), which kept it private until the preprint was out. The project lead took the [decision of 1 December 2026](../decisions.md#repository-release-and-documents) and made the change without any announcement. The page lists what has held since then: free hosted runners, the rulesets on branches and tags, the one merge method, the security features and the limits on outside contributions.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Cn of a decision: a numbered point inside that decision, such as C22 of [D-1066](../decisions.md#rules-of-the-code).
- Qnnn: an open question to the organisation, such as Q175 on the owner of PACHA's rights.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| public repository | A repository that anyone can read; only its collaborators can change it. | From 1 December 2026, anyone can read PACHA's code and history. |
| standard hosted runner | One of GitHub's own machines that runs a job of a workflow; GitHub charges nothing for it in a public repository. | `systems.yml` runs the Python suite on a hosted Windows machine. |
| ruleset | A named set of GitHub rules on branches or tags. A ruleset that no account may bypass binds every account, the administrators included. | The ruleset on main refuses a merge without the status pacha/checks. |
| status pacha/checks | The commit status that the program on the node posts on a pull request's head once `scripts/check.sh` has run there ([D-1119](../decisions.md#rules-of-the-code)). | A head whose checks all passed carries a green pacha/checks. |
| merge commit | A commit that joins a branch to main and keeps the branch's own commits ([D-1084](../decisions.md#repository-release-and-documents)). | Each pull request reaches main as «Merge pull request #n». |
| secret scanning with push protection | GitHub's search for strings shaped like a real service's key or token, which refuses a push that holds one. | A test that needs a key-shaped value builds it from parts in code. |
| Dependabot alert | GitHub's notice that a package in a lock file has a published advisory. | An advisory against a package of `window/package-lock.json` opens an alert. |
| CodeQL code scanning | GitHub's analysis of the code for security faults on main and on every pull request, with an alert for each finding. | An alert names a rule and a file, and a task changes that file. |
| private vulnerability reporting | A GitHub form through which anyone reports a security fault to the maintainers without making it public. | A reader reports a fault of the local API without opening a public issue. |
| interaction limit | A GitHub setting that, for a set time, lets only some accounts open issues and pull requests or comment. | Until 1 June 2027, only collaborators open issues. |

## Status

Accepted. The project lead decided it on 1 December 2026. This record supersedes [ADR-0028](0028-private-repository-until-the-preprint-superseded.md), and with it the clause of [D-1065](../decisions.md#repository-release-and-documents) that kept the repository private until the preprint.

## Context

[D-1065](../decisions.md#repository-release-and-documents) kept the repository private until PACHA's preprint was out. A private repository on GitHub's free plan got 12 US dollars of build time a month, so the Windows and macOS runs of `systems.yml` were rationed. GitHub enforced no branch rule on it, so the project's own checks alone protected main ([D-1103](../decisions.md#repository-release-and-documents)): the coordinating agent alone merged, and a hook stopped pushes to main.

## Decision

The project lead made the repository public on 1 December 2026, before the preprint and without any announcement. The following has held since then:

- Standard hosted runners cost nothing in a public repository, so the Windows and macOS runs of `systems.yml` are free.
- A ruleset on main refuses any merge without the status pacha/checks, takes changes only through pull requests with a merge commit, and forbids force pushes and deletion. A second ruleset forbids the deletion of any branch. A third forbids creating, moving or deleting a version tag until the coordinator opens it for the release. No account may bypass the three rulesets.
- A merge commit is the only merge method that the repository offers.
- Secret scanning with push protection, Dependabot's alerts, CodeQL's code scanning and private vulnerability reporting are on.
- Until 1 June 2027, only the repository's collaborators can open issues or pull requests, or comment. The workflows of a pull request from outside the repository wait for a maintainer's approval.

## Consequences

GitHub now enforces C21 of [D-1066](../decisions.md#rules-of-the-code) and [D-1084](../decisions.md#repository-release-and-documents) for every account, and the node's checks stay the merge gate through pacha/checks. The project lead's [decision of 1 December 2026](../decisions.md#repository-release-and-documents) also keeps the workflows' starts for now. `systems.yml` keeps its schedule, and `pull-request.yml` starts only by hand, until the Python suite passes on Windows and on macOS on main. A task then runs the checks of the three systems on every pull request.

Anyone can now read the whole history, so the secret scanner and the forbidden paths of C22 of [D-1066](../decisions.md#rules-of-the-code) guard a public record. Push protection adds a second guard, and a test value shaped like a key is therefore built from parts in code.

The following points of [D-1065](../decisions.md#repository-release-and-documents) and [D-1074](../decisions.md#repository-release-and-documents) did not change:

- The installers stay unsigned, so Windows warns before it installs one. No certificate was bought, and the SignPath Foundation signs only a released project ([ADR-0028](0028-private-repository-until-the-preprint-superseded.md)).
- The owner of PACHA's rights is still unnamed (Q175), so the copyright line still waits. [D-1065](../decisions.md#repository-release-and-documents) asked for the name before the repository went public.
- The updates still come from a releases folder inside the organisation's cloud folder, and they move to GitHub after the preprint ([ADR-0042](0042-uninstall-keeps-the-data-and-updates-come-from-the-cloud-folder.md)).

## Governance

The coordinator alone changes a setting, a ruleset or a security feature of the repository. No task changes one, pushes a tag, or publishes, announces or links the repository outside GitHub. When GitHub refuses a push for a key-shaped string, the commit changes, and nobody asks GitHub to let the string through. The hook that stops pushes to main and the rules of [D-1103](../decisions.md#repository-release-and-documents) stay in force beside the rulesets.

## Notes

[ADR-0028](0028-private-repository-until-the-preprint-superseded.md) stays as history. [ADR-0027](0027-repository-owner-and-creation.md) records who owns and created the repository, and [ADR-0042](0042-uninstall-keeps-the-data-and-updates-come-from-the-cloud-folder.md) where the updates come from. The interaction limit lapses on 1 June 2027, and from then any GitHub account can open an issue.
