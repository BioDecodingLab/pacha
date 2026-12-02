<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0027: Hold the repository under the research group's GitHub organisation

## Overview

This record says who owns PACHA's repository and who creates it. [D-1064](../decisions.md#phase-5-implementation-november-2026) chose an organisation of the project lead, [D-1077](../decisions.md#phase-5-implementation-november-2026) corrected it to an existing organisation of the supervisor's research group, and [D-1078](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) changed who creates the repository. The page gives the final rule and the effect on branch protection.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| GitHub organisation | An account that owns repositories; it can add owners and teams later ([D-1064](../decisions.md#phase-5-implementation-november-2026)). | The supervisor owns the organisation, and the project lead is a member. |
| private repository | A repository that only its members read. PACHA's was private from its creation until 1 December 2026, when the project lead made it public ([ADR-0044](0044-make-the-repository-public.md)). | Until that day, nobody outside the organisation read the code. |
| branch rule | A GitHub setting that protects a branch. GitHub's free plan enforced none on the private repository ([D-1078](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and from 1 December 2026 rulesets protect main and every branch ([ADR-0044](0044-make-the-repository-public.md)). | The ruleset on main refuses a push to main. |
| two-factor sign-in | A sign-in that needs a second proof beside the password; every account that can change the code uses it (C26 of [D-1066](../decisions.md#rules-of-the-code)). | The project lead's account already signs in this way ([D-1077](../decisions.md#phase-5-implementation-november-2026)). |
| Apache License 2.0 | The licence of PACHA's code ([D-282](../decisions.md#product-and-documents)). | The first commit holds its text. |

## Status

Accepted. [D-1077](../decisions.md#phase-5-implementation-november-2026) corrects it, and [D-1078](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) amends it on who creates the repository.

## Context

[D-1064](../decisions.md#phase-5-implementation-november-2026) named a new GitHub organisation that the project lead would own. [D-1077](../decisions.md#phase-5-implementation-november-2026) found that the research group already has an organisation, owned by the supervisor, where the project lead is a member who may create private repositories.

## Decision

PACHA's repository goes under the existing GitHub organisation of the supervisor's research group ([D-1077](../decisions.md#phase-5-implementation-november-2026)). Claude creates the repository through the project lead's browser, and the repository is private ([D-1078](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Its README carries PACHA's logo. Its first commit holds the short README, the text of the Apache License 2.0 ([D-282](../decisions.md#product-and-documents)), the rules that keep local data and secrets out, and the opening page of `docs/`.

## Consequences

The first commit was pushed with the project lead's own Git sign-in. The organisation is on GitHub's free plan, which does not enforce branch rules on a private repository. The rule of C21 of [D-1066](../decisions.md#rules-of-the-code), no direct push to the main branch, therefore holds through the coordinator, who alone merges, and through a hook that stops pushes to the main branch, until the repository goes public.

## Governance

The coordinator alone merges, after review, with a merge commit, and no branch is deleted ([D-1084](../decisions.md#repository-release-and-documents)). The hook stops pushes to main. Every account that can change the code signs in with two factors, and keys live only in GitHub's encrypted secrets (C26 of [D-1066](../decisions.md#rules-of-the-code)).

## Notes

[D-1077](../decisions.md#phase-5-implementation-november-2026) corrects the name that [D-1064](../decisions.md#phase-5-implementation-november-2026) checked: the organisation of [D-1064](../decisions.md#phase-5-implementation-november-2026) was a different name that nobody used. [D-1065](../decisions.md#repository-release-and-documents) kept the repository private until the preprint ([ADR-0028](0028-private-repository-until-the-preprint-superseded.md)), and the project lead made it public on 1 December 2026 ([ADR-0044](0044-make-the-repository-public.md)). From then on, GitHub's rulesets enforce C21 of [D-1066](../decisions.md#rules-of-the-code) for every account. The logo in the README is the mark of the prototypes: a camera frame with the sun and a keyboard ([D-219](../decisions.md#phase-2-requirements-september-to-november-2026)). The repository's README keeps the authorship as it stands, while the software names no organisation ([D-1082](../decisions.md#repository-release-and-documents)).
