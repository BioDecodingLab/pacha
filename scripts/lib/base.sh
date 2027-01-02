#!/usr/bin/env bash
# The base of a check run: the commit whose files the run compares with the files on disk, so
# that a check can read only what a branch or the last merge changed (D-1119).
#
# On a branch, the base is the merge base of origin/main and HEAD, where the branch left main.
# The program checks main on a HEAD that origin/main already holds. There the merge base is
# HEAD itself and would select no file, so the base is HEAD's first parent, main before the
# last merge. The same rule holds when main moves on while the program checks an older merge.
#
# An own run, which the program did not start, measures its change from the merge base alone,
# also when origin/main holds HEAD, as before a branch's first commit; branch_point gives it
# (scripts/lib/browsers.sh defines the two classes of run). HEAD's first parent would add main's
# last merge, which serves only the program's check of main.
#
# run_base and branch_point print their failure on standard output and return 1, so that a check
# can copy the reason into its own log. head_is_on_main prints nothing, and changed_files leaves
# git's message on standard error and returns git's own status. inputs_unchanged tells a check that
# may skip whether the branch changes none of the files that decide the check's verdict, and
# differs_on_disk tells an own run whether it changed anything.

# Succeed when origin/main holds HEAD, as in the program's check of main. Without origin/main,
# HEAD counts as a branch, and run_base then fails.
head_is_on_main() {
  git merge-base --is-ancestor HEAD origin/main 2>/dev/null
}

# Print the base of the run: the merge base on a branch, HEAD's first parent on main. Fails
# without origin/main, when origin/main shares no commit with HEAD, and when HEAD is on main
# but has no parent.
run_base() {
  if head_is_on_main; then
    git rev-parse --verify --quiet 'HEAD^1' || {
      echo "HEAD is on main and has no parent, so the run has no base to compare with"
      return 1
    }
    return
  fi
  branch_point
}

# Print the merge base of origin/main and HEAD, where the branch left main. Before a branch's
# first commit, origin/main holds HEAD, and the merge base is HEAD itself. Fails without
# origin/main and when origin/main shares no commit with HEAD.
branch_point() {
  if ! git rev-parse --verify --quiet 'origin/main^{commit}' >/dev/null; then
    echo "the repository holds no origin/main, so the run has no base to compare with;" \
      "fetch origin first"
    return 1
  fi
  git merge-base origin/main HEAD || {
    echo "origin/main and HEAD share no commit, so the run has no base to compare with"
    return 1
  }
}

# Print each tracked file whose text on disk differs from the base, committed or not, each
# ended by a NUL byte. A file deleted since the base is left out, because no check can read it,
# and a renamed file counts under its new name. A file that git does not track is left out too,
# as git's own list of files leaves it out, so a check never reads more files than before.
changed_files() {
  git diff --name-only -z --no-renames --no-ext-diff --diff-filter=d "$1" --
}

# Succeed when HEAD is on a branch and every given path on disk, committed or not, equals the
# path at the branch's base, so a check that reads only those paths would give main's verdict. A
# path may name a folder, which stands for every file under it. A deleted or added file counts as
# a change, and so does a file that git neither tracks nor ignores, such as a new test before its
# first commit, because the check would read it and git diff leaves it out (D-1114). Fail on main,
# where every check runs in full, and whenever the base or the comparison fails, so a doubt never
# skips a check (D-1119). Either way the function prints its reason.
inputs_unchanged() {
  local base untracked status=0
  if head_is_on_main; then
    echo "origin/main holds HEAD, so this check runs in full"
    return 1
  fi
  if ! base=$(run_base); then
    echo "$base, so this check runs in full"
    return 1
  fi
  # git diff --quiet exits with 1 on a difference and with 128 on an error.
  git diff --quiet --no-renames --no-ext-diff "$base" -- "$@" || status=$?
  if [ "$status" -eq 1 ]; then
    echo "the branch changes one of its inputs since $base, so this check runs: $*"
    return 1
  fi
  if [ "$status" -ne 0 ] || ! untracked=$(git ls-files --others --exclude-standard -- "$@"); then
    echo "git could not compare the inputs with $base, so this check runs in full"
    return 1
  fi
  if [ -n "$untracked" ]; then
    echo "its inputs hold a file that git does not track yet, so this check runs: $untracked"
    return 1
  fi
  echo "the branch changes none of its inputs since $base: $*"
}

# Succeed when a tracked file on disk differs from the base, committed or not, or when the disk
# holds a file that git neither tracks nor ignores, such as a new spec file before the branch's
# first commit. A failed comparison counts as a difference, so a doubt never takes the run for
# one that changed nothing.
differs_on_disk() {
  local untracked
  if ! git diff --quiet --no-renames --no-ext-diff "$1" --; then
    return 0
  fi
  untracked=$(git ls-files --others --exclude-standard) || return 0
  [ -n "$untracked" ]
}
