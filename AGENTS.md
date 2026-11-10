# Instructions for coding agents

## Context and planning

- Read this file and the available implementation plan, SRS, architecture notes, and handoff notes before changing the application.
- Keep project context in the repository so a teammate or coding agent can understand the work after cloning it.
- Include planning documents, architecture references, handoff notes, and other project Markdown files in relevant commits. Do not omit them merely because they are documentation.
- Phase ownership remains a team decision; follow the latest agreed allocation and scope.

## Before every commit

1. Inspect the working tree and review the exact staged changes, including newly added files.
2. Include all files relevant to the completed work package, including its planning and documentation updates. Identify any remaining project files that should be included rather than silently leaving them behind.
3. Never stage or commit real `.env` files, environment-specific `.env.*` files, credentials, tokens, or secrets, even in this private repository. Do not use forced staging to bypass these exclusions.
4. A sanitized `.env.example` is the only environment-file exception: it may contain variable names, safe defaults, and empty placeholders, but no real credentials.
5. Exclude generated caches, temporary artifacts, local environments, and private runtime data. Review untracked files before adding them; do not blindly stage the whole workspace.
6. Run the checks appropriate to the work and record material limitations in the handoff or commit summary.
7. Commit or push only within the user's authorized scope. This file does not itself authorize a push, merge, deployment, or repository-wide cleanup.

If a real environment file is already tracked, `.gitignore` does not protect it. Stop staging that file, report the issue without printing its contents, and handle removal or exposed-credential remediation explicitly.
