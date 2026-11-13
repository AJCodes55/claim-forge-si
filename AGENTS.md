# Instructions for coding agents

## Context and planning

- Read this file and the available implementation plan, SRS, architecture notes, and handoff notes before changing the application.
- Keep project context in the repository so a teammate or coding agent can understand the work after cloning it.
- Include planning documents, architecture references, handoff notes, and other project Markdown files in relevant commits. Do not omit them merely because they are documentation.
- Phase ownership remains a team decision; follow the latest agreed allocation and scope.

## Project memory (read at session start, maintain while working)

1. `docs/HANDOVER.md`: current state, in progress, broken, avoid. Read first; update at session end.
2. `docs/CONSTRAINTS.md`: what must never be done; includes the explicit-comments rule.
3. `docs/ARCHITECTURE.md` and `docs/FLOW.md`: system map and call paths; update FLOW when a call path changes.
4. `docs/DECISIONS.md`: add an entry for every meaningful decision, with the reasoning and rejected options.
5. `docs/work/`: one file per feature or bug (template in `docs/work/README.md`), from scoping to verification.
6. `docs/ROLLBACK.md`: record the rollback commit before risky changes; known-good checkpoints.

## Before every coding session

- Check: "Is my local repository updated with the main branch on GitHub? If not, update the local repository."
- Inspect the current branch and working tree, then fetch `origin` before comparing with `origin/main`. Do not rely on an old local tracking reference.
- On a clean local `main`, update with `git merge --ff-only origin/main` when behind.
- On a feature branch, check whether it contains current `origin/main`; integrate missing changes with a normal merge when clean and appropriate, preserving existing commits. Do not silently switch branches or rewrite published history.
- Preserve uncommitted work. If local changes, conflicts, or divergent `main` prevent a safe update, explain the specific situation and resolve it without overwriting teammates' or user changes. Never use a destructive reset, forced checkout, or automatic stash/discard to make an update succeed.
- If fetching fails, report that remote freshness could not be verified; do not claim the repository is up to date.

## Branches: one per work package, never forgotten

1. Read the "Active branch" line in `docs/HANDOVER.md` first. It names the branch that holds open work, if any.
2. One branch per work package (a phase sub-part such as 3A, or a bug), not per session. Several sessions continue the same branch until its pull request is merged. Name it `feature/<phase>-<topic>` or `fix/<topic>`.
3. Before creating a branch, run `git fetch origin --prune`, then `git branch -a --no-merged origin/main` and read the result:
   - If the current branch has unmerged work and the task continues it, keep working on it.
   - If any other branch has unmerged work, stop and ask the user whether to finish and merge it first, build the new branch on top of it, or set it aside. Never start from `main` as if that work did not exist.
   - Only when nothing relevant is unmerged, create the new branch from up-to-date `origin/main` (`git switch -c <name> origin/main`).
4. When you create, push or finish a branch, update the "Active branch" line in `docs/HANDOVER.md` in the same commit: branch name, merged or not, and the pull request number if one exists.
5. After a pull request is merged, switch to `main`, fast-forward it, and set the "Active branch" line to "none".

## Feature and phase completion

- The user has authorized committing and pushing after every completed feature and every completed phase. Continue without asking for routine confirmation each time.
- Complete the relevant checks, review the staged diff, include related planning/Markdown/handoff updates, then commit and push the work to its agreed branch.
- If a phase finishes with no new changes beyond already pushed feature commits, verify the branch is synchronized and report the phase checkpoint; do not create an empty commit merely to push again.
- Fetch before pushing and preserve remote work. If the remote advanced, integrate safely and rerun affected checks. Never force-push or merge a pull request without separate authorization.
- Report what was pushed, its branch, relevant checks, and any remaining limitations. If a push fails, retain the local commit and report the actual failure.

## Before every commit

1. Inspect the working tree and review the exact staged changes, including newly added files.
2. Include all files relevant to the completed work package, including its planning and documentation updates. Identify any remaining project files that should be included rather than silently leaving them behind.
3. Never stage or commit real `.env` files, environment-specific `.env.*` files, credentials, tokens, or secrets, even in this private repository. Do not use forced staging to bypass these exclusions.
4. A sanitized `.env.example` is the only environment-file exception: it may contain variable names, safe defaults, and empty placeholders, but no real credentials.
5. Exclude generated caches, temporary artifacts, local environments, and private runtime data. Review untracked files before adding them; do not blindly stage the whole workspace.
6. Run the checks appropriate to the work and record material limitations in the handoff or commit summary.
7. Commit and push completed features/phases under the standing authorization above. A merge of a pull request, deployment, destructive cleanup, or unrelated publication requires separate authorization.

If a real environment file is already tracked, `.gitignore` does not protect it. Stop staging that file, report the issue without printing its contents, and handle removal or exposed-credential remediation explicitly.
