#!/usr/bin/env bash
# The lasting caches of scripts/check.sh: mypy's caches, one per system that mypy checks as, and
# the Rust build folder. They outlive a run and serve every worktree of the clone, so a run reuses
# what earlier runs checked or built. A slot may hold another worktree's work, so each caller
# keeps its verdict to its own files. check_mypy hands mypy absolute paths, so mypy hashes a file
# whose entry another worktree wrote, and take_rust_target removes the repository's own crates
# from its slot before cargo builds (D-1119).
#
# Each cache has CACHE_SLOTS slots: a folder each, with a lock file beside it. A run takes the
# first slot whose lock no other run holds, so two runs at once never write one folder. Two
# mypy runs on one cache can read each other's half-written entries, as the hook «mypy» did on
# 20 November 2026. Two cargo runs on one build folder wait on cargo's lock, but cargo lets go
# of it before it runs the tests. On 2 December 2026 another worktree rebuilt the crate in the
# same folder while a run's tests ran, so it could replace a test binary that the run had not
# yet started. The node runs up to four check runs at once, hence four slots. When every slot is
# taken, the check builds in the folder that its caller names, as before these caches.
#
# On 2 December 2026, at a load of 50 to 66, mypy took 49 s without a cache, 18 s on a cache
# that another worktree filled and 1 s on its own. On 3 December 2026, at a load near 80, clippy
# and cargo test took 57 s one after the other in an empty build folder, and 28 s in a slot whose
# registry crates an earlier run had built.

# Four slots take about 350 MB for each system's mypy cache and about 2.3 GB for the Rust build.
CACHE_SLOTS=4
# The descriptor of the lock that this shell opened last, so the shell can let it go.
CACHE_LOCK=

# Print the folder of the lasting caches: PACHA_CHECK_CACHE, or else the folder pacha-checks
# inside the clone's own git folder, which every worktree of the clone shares and git ignores.
# On the node, that folder lies on the worktrees' local disk, while the home folder lies on a
# network disk where git once hung.
cache_root() {
  if [ -n "${PACHA_CHECK_CACHE:-}" ]; then
    realpath -m "$PACHA_CHECK_CACHE"
    return
  fi
  local common
  common=$(git rev-parse --path-format=absolute --git-common-dir) || return 1
  echo "$common/pacha-checks"
}

# Take the first free slot of the lasting cache that the first argument names, and set the
# variable that the second argument names to the slot's folder. The lock lasts until this shell
# lets it go and every process that this shell starts meanwhile ends, since each inherits it.
# Without a free slot, without flock or without the folder, the variable takes the third
# argument instead. The function prints which folder the cache uses and never fails, so a check
# still runs in full when no slot serves it.
take_cache_slot() {
  # The locals carry the prefix «cache_», so printf -v never sets one of them in place of the
  # caller's variable.
  local cache_name=$1 cache_fallback=$3 cache_root cache_slot cache_lock
  printf -v "$2" '%s' "$cache_fallback"
  CACHE_LOCK=
  if ! command -v flock >/dev/null; then
    echo "flock is missing, so $cache_name uses $cache_fallback"
    return 0
  fi
  if ! cache_root=$(cache_root) || ! mkdir -p "$cache_root/$cache_name"; then
    echo "the lasting caches have no folder, so $cache_name uses $cache_fallback"
    return 0
  fi
  for ((cache_slot = 1; cache_slot <= CACHE_SLOTS; cache_slot++)); do
    exec {cache_lock}>>"$cache_root/$cache_name/$cache_slot.lock" || continue
    if flock --nonblock "$cache_lock"; then
      CACHE_LOCK=$cache_lock
      printf -v "$2" '%s' "$cache_root/$cache_name/$cache_slot"
      echo "$cache_name uses its lasting cache $cache_root/$cache_name/$cache_slot"
      return 0
    fi
    exec {cache_lock}>&-
  done
  echo "other runs hold all $CACHE_SLOTS slots of $cache_name, so it uses $cache_fallback"
}

# Close this shell's descriptor of the lock that take_cache_slot opened last. The processes that
# the shell started meanwhile keep the slot until they end.
let_go_of_cache_slot() {
  if [ -n "$CACHE_LOCK" ]; then
    exec {CACHE_LOCK}>&-
    CACHE_LOCK=
  fi
}
