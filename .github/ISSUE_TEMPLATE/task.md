---
name: Task
about: One task of the project board, which one pull request closes.
title: "<type>(<scope>): <what the change does>"
---

<!--
A task is one issue of the board «PACHA · Phase 5», and one pull request
closes it. The title is a Conventional Commit's title, such as
«fix(media): keep a card's last file». Name no real person, and neither the
client organisation nor the university: use roles and invented names.
docs/contributing.md describes how a change enters PACHA.
-->

Goal: <!-- One sentence: what holds once the task is done. -->

Why this task exists.
<!-- The condition that calls for the change, and what it costs today. -->

Operations and use cases.
<!-- The operations of the catalog and the flows of the use cases that the
task covers, such as UC-14 V1, or «none». -->

Scope:

- <!-- What the change builds or changes, one item per line. -->

Tests. <!-- The tests that the pull request adds or must pass. -->

Docs: <!-- The pages of docs/ that change with the code. -->

Done:
<!-- The conditions that close the issue: `bash scripts/check.sh` passes,
the pages of docs/ are updated, and every decision named is a link to its
heading in docs/decisions.md. -->

Task key: <!-- A short key in capitals, such as `S17-WIN`. -->

Depends on:

- <!-- The key of each task that must merge first, or «none». -->
