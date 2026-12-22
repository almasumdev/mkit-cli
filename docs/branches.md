# Git branches

The same rule for every app repo.

1. **Two branches stay for good: `dev` and `main`.** Never delete or rename
   either one, on this computer or on the remote. Never force push them.

2. **All work lives on `dev`.** Merge every finished change into `dev`.
   Internal and closed testing releases go out from `dev`: `mkit deploy`
   commits the version bump on the branch you are on and pushes only that
   branch.

3. **`main` moves only when a version is live in production.** Move it up to
   the exact commit that went live (its version bump commit), not to newer
   work on `dev`, and only by fast-forward:

   ```bash
   git log dev --oneline --grep "^chore: bump version to "   # find the release commit
   git switch main
   git merge --ff-only <release commit>
   git push
   git switch dev
   ```

   `mkit promote` does not touch branches, so this is always its own step.
   Never commit directly on `main`. Before the first production release,
   `main` stays where it is.

4. **A big change or parallel work gets a short-lived branch** (and a
   worktree) from `dev`, and is merged back into `dev`:

   ```bash
   git worktree add -b <branch> <folder> dev
   # work and commit in <folder>, then in the app's main checkout:
   git switch dev
   git merge <branch>
   git push
   ```

5. **Clean up only what is merged and confirmed.** A branch other than `dev`
   and `main` is deleted, locally and on the remote, with its worktree, only
   when it is fully merged into `dev` and the owner confirmed the merged
   result. Run these one at a time and stop at the first one that fails:

   ```bash
   git fetch
   git -C <folder> status --porcelain                 # must print nothing
   git merge-base --is-ancestor <branch> dev          # must succeed
   git merge-base --is-ancestor origin/<branch> dev   # must succeed, if it was pushed
   git worktree remove <folder>
   git switch dev
   git branch -d <branch>
   git push origin --delete <branch>                  # if it was pushed
   ```

   If the branch holds commits `dev` does not have, or its worktree holds
   uncommitted or untracked files, stop and ask. Never use `git branch -D` or
   `--force`. Do not skip the `merge-base` checks: `git branch -d` alone also
   accepts a branch that is merged only into its own remote copy.

6. **An urgent fix for the live version** branches from `main`. Start with a
   clean working tree, because `mkit deploy` commits whatever is pending.

   ```bash
   git switch -c <fix branch> main
   git push -u origin <fix branch>
   # fix, commit, then release with mkit deploy
   git switch main
   git merge --ff-only <release commit>   # once it is live in production
   git push
   git switch dev
   git merge <fix branch>
   git push
   ```

   Merging the fix into `dev` is not optional: without it, `main` cannot
   fast-forward to any later release from `dev`.

   `mkit deploy` adds 1 to the version code in the branch, and `dev` may have
   used higher codes in testing. Check `mkit status` first. If so, set the
   version code on the fix branch to the highest one there and commit it. When
   you merge into `dev`, keep the higher version code.

7. **An app that has only `main`:** create `dev` from the newest work.

   ```bash
   git switch -c dev <newest work>   # main, or the branch that is ahead of it
   git push -u origin dev
   ```

   Leave `main` at the last production release, or where it is if nothing is
   live yet. If `main` is already past the live release, leave it there too:
   moving it back needs a force push.
