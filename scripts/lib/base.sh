#!/usr/bin/env bash
# The base of a check run: the commit whose files the run compares with the files on disk, so
# that a check can read only what a branch or the last merge changed (D-1119).
#
# On a branch, the base is the merge base of origin/main and HEAD, where the branch left main.
# The program checks main on a HEAD that origin/main already holds. There the merge base is
# HEAD itself and would select no file, so the base is HEAD's first parent, main before the
# last merge. The same rule holds when main moves on while the program checks an older merge.
#
# run_base prints its failure on standard output and returns 1, so that a check can copy the
# reason into its own log. head_is_on_main prints nothing, and changed_files leaves git's
# message on standard error and returns git's own status.

# Succeed when origin/main holds HEAD, as in the program's check of main. Without origin/main,
# HEAD counts as a branch, and run_base then fails.
head_is_on_main() {
  git merge-base --is-ancestor HEAD origin/main 2>/dev/null
}

# Print the base of the run: the merge base on a branch, HEAD's first parent on main. Fails
# without origin/main, when origin/main shares no commit with HEAD, and when HEAD is on main
# but has no parent.
run_base() {
  if ! git rev-parse --verify --quiet 'origin/main^{commit}' >/dev/null; then
    echo "the repository holds no origin/main, so the run has no base to compare with;" \
      "fetch origin first"
    return 1
  fi
  if head_is_on_main; then
    git rev-parse --verify --quiet 'HEAD^1' || {
      echo "HEAD is on main and has no parent, so the run has no base to compare with"
      return 1
    }
    return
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
