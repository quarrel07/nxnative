#!/usr/bin/env bash
# Fork updater (quarrel07/nxnative): NxNative.app's "Check for Updates" and "Update & Relaunch" run this instead of
# downloading seedds' release, so an update keeps our patches on fork-release.
#
#   fork_update.sh check  <checkout> <built commit>   prints "BEHIND <n>", "LOCAL <n>", "UPSTREAM <sha>" and up to 30 "NOTE <subject>" lines
#   fork_update.sh update <checkout> [--upstream]     builds gui/dist/NxNative.app from fork-release, prints "APP <path>"; with --upstream it first
#                                                     rebases fork-release onto upstream/main (only when asked: Check for Upstream Changes)
#
# BEHIND: upstream commits not yet in fork-release. LOCAL: commits in fork-release that the running app was not built from.
# A rebase that stops on a conflict is undone (git rebase --abort), so the checkout is left exactly as it was; exit status 3.
# A conflict only in the generated docs/agents/game-patches.md is resolved by writing the page again.
set -euo pipefail
ulimit -t 3600       # CPU seconds per process (swift build, git)
ulimit -f 4194304    # 4 GB per file (bash counts 1 KB blocks); the native build system below runs under it
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin:$PATH"

mode="${1:?mode}"; repo="${2:?checkout}"; upstream="${3:-}"
cd "$repo"
branch="fork-release"

fetch() { git fetch --quiet upstream main; }

case "$mode" in
check)
    built="${3:-}"
    fetch
    echo "BEHIND $(git rev-list --count "$branch..upstream/main")"
    if [[ -n "$built" ]] && git cat-file -e "$built^{commit}" 2>/dev/null; then
        echo "LOCAL $(git rev-list --count "$built..$branch")"
        git log --format='MINE %s' "$built..$branch"
    else
        echo "LOCAL 0"
    fi
    echo "UPSTREAM $(git rev-parse --short=12 upstream/main)"
    git log --format='NOTE %s' "$branch..upstream/main"
    ;;
update)
    [[ "$(git symbolic-ref --short HEAD)" == "$branch" ]] || { echo "The checkout is on $(git symbolic-ref --short HEAD 2>/dev/null || echo a detached HEAD), not $branch." >&2; exit 2; }
    [[ -z "$(git status --porcelain --untracked-files=no)" ]] || { echo "The checkout has uncommitted changes. Commit or put them aside, then update again." >&2; exit 2; }
    echo "STAGE Fetching upstream…"
    fetch
    # Commits pushed to the fork from another checkout or worktree are not in this branch yet: take them first, or the
    # rebase and the force push below would drop them from the fork (2026-12-17: three commits lost that way).
    if git fetch --quiet origin "$branch" 2>/dev/null; then
        remote="$(git rev-parse FETCH_HEAD)"
        if ! git merge-base --is-ancestor "$remote" "$branch"; then
            if git merge-base --is-ancestor "$branch" "$remote"; then
                git merge --quiet --ff-only "$remote"
            else
                echo "The fork's $branch on GitHub has commits this checkout does not, and this checkout has commits GitHub does not. Bring them together first, then update again." >&2
                exit 2
            fi
        fi
    fi
    if [[ "$upstream" == "--upstream" && "$(git rev-list --count "$branch..upstream/main")" != "0" ]]; then
        echo "STAGE Rebasing fork-release onto upstream…"
        # Keep the commit games were built from: the rebase gives our commits new hashes, and the app compares each game's
        # commit with HEAD by content, which needs git to still have it (unreferenced commits are pruned after a while).
        old="$(git rev-parse "$branch")"
        git update-ref "refs/nxnative/built/$old" "$old"
        # docs/agents/game-patches.md is generated from the patches (dm/tools/docs_patches.py), so both sides adding patches
        # conflicts there at every step: a step whose only conflict is that page writes it again and goes on.
        gen="docs/agents/game-patches.md"
        py="$(command -v /opt/homebrew/bin/python3 || command -v /usr/local/bin/python3 || echo python3)"   # it needs Python 3.10 or later; macOS's own is 3.9
        stopped=0
        git rebase --quiet upstream/main >/dev/null 2>&1 || stopped=1
        while (( stopped )) && [[ "$(git diff --name-only --diff-filter=U)" == "$gen" ]] \
              && "$py" dm/tools/docs_patches.py >/dev/null 2>&1 && git add "$gen"; do
            stopped=0
            GIT_EDITOR=true git rebase --continue >/dev/null 2>&1 || stopped=1
        done
        if (( stopped )); then
            files="$(git diff --name-only --diff-filter=U | tr '\n' ' ')"
            git rebase --abort
            echo "Upstream changes conflict with our patches in: ${files:-unknown files}. Nothing was changed; resolve the conflict in $repo and update again." >&2
            exit 3
        fi
    fi
    echo "STAGE Building NxNative.app…"
    log="$repo/gui/dist/fork_update.log"; mkdir -p "$repo/gui/dist"
    # --build-system native records the SDK the app is built with (the current one), so SwiftUI lays the app out by the
    # current system's rules. Swift's default build system records SDK 15.0 instead, which gives the old layout; it is also
    # stopped by a per-file size limit (SIGXFSZ) although it writes no large file.
    if ! ./gui/build_app.sh --build-system native >"$log" 2>&1; then
        echo "Building NxNative.app failed; the log is $log:" >&2; tail -5 "$log" >&2; exit 4
    fi
    # Backup on GitHub (best effort): main mirrors upstream, fork-release holds our patches.
    echo "STAGE Pushing to the fork…"
    git push --quiet origin upstream/main:refs/heads/main 2>/dev/null || true
    git push --quiet --force-with-lease origin "$branch" 2>/dev/null || true
    echo "APP $repo/gui/dist/NxNative.app"
    ;;
*) echo "unknown mode $mode" >&2; exit 64 ;;
esac
