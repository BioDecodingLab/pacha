#!/usr/bin/env bash
# Scan for secrets twice: the staged change that is about to become a commit, and every
# commit that HEAD already holds. A key that a later commit deletes stays in the history,
# which goes public with the preprint, so the second scan reads the history too (C22 of
# D-1066, D-1065). --redact keeps a found secret out of the hook's own output.

# pre-commit runs every hook from the root of the repository, so «.» is the repository.

set -euo pipefail

gitleaks git --pre-commit --staged --redact --no-banner --exit-code 1 .
gitleaks git --redact --no-banner --exit-code 1 --log-opts=HEAD .
