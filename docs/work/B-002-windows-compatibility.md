# B-002 Windows compatibility blockers

Status: DONE LOCALLY; REVIEW PENDING (no commit or push)
Started: 2026-11-14 | Branch: feature/phase3-pii-handling | Base: 28c906e
Local PII work F-014 is preserved. No staging, commits or pushes are authorized.

## Scope
Fix Windows timezone availability, secure upload creation and byte-exact frozen checkouts without weakening upload protections or regenerating evaluation data. User approved Windows-only tzdata. Keep this prerequisite fix on the existing local PII branch to avoid losing uncommitted work.

## Baseline
35 inherited failures after a temporary timezone path: 34 POSIX upload failures and 1 freeze-integrity test. Canonical Git objects match every freeze hash; 18 checkout files differ only by newline conversion.

## Rollback
Git base 28c906e. This work touches independent file-security helpers, upload call sites, platform-specific permission assertions, .gitattributes, approved timezone dependency/lock and focused tests. Do not discard the existing PII changes. The old partial virtual environment was preserved under var/windows-fix-venv-backup before rebuilding.

## Steps
- [x] Lock Windows-only timezone data and verify without PYTHONTZPATH.
- [x] Preserve exact frozen bytes with Git attributes and verified canonical-byte repair.
- [x] Use platform-native private exclusive file creation; retain POSIX no-follow behavior.
- [x] Test permissions, collision preservation and link rejection, then run full offline suite.

## Verification
- Approved `tzdata` Windows-only dependency locked to 2026.6. `uv sync --locked --link-mode copy` and normal `uv run python` resolve America/Chicago and import the project without a temporary timezone path.
- Focused native upload/freeze suite: 30 passed, 2 skipped (1.19 s).
- Full offline suite: `uv run pytest -q --tb=short -rs` -> 673 passed, 2 skipped (47.45 s). All 35 inherited failures are resolved. Report: `var/pii-verification/windows-fixed-suite.txt` (private, ignored).
- Two skips require real file-symlink creation privileges unavailable to this Windows account. They do not skip traversal/unknown-artifact tests, real Windows directory-junction rejection, exclusive creation/collision preservation, native current-user-only ACL checks, or ACL-failure fail-closed tests. No privilege escalation in the product or OS setting changes are used to make tests pass.
- All frozen worktree hashes equal the original manifest. Canonical Git bytes and index object IDs match; `git diff -- data/` is empty. Data contents, labels, freeze manifest and dataset version are unchanged.
- `.gitattributes` reports text unset for frozen JSON/replay paths and PDF text/diff/merge unset. No global Git configuration was changed.
- No live weather/model calls, staging, commits or pushes. Native macOS run has not been performed.

## Implementation and security
- POSIX keeps O_EXCL/O_NOFOLLOW and 0600. Windows uses CreateFileW CREATE_NEW with OPEN_REPARSE_POINT, a protected current-user-only DACL and noninheritable handles. New Windows upload directories receive the same user-only ACL with inheritance for children. Descriptor/ACL failure aborts creation; no O_NOFOLLOW=0 or permissionless fallback.
- Root symlinks/junctions are rejected. Exclusive-create collision cleanup no longer deletes an existing file/link that this operation did not create.
- Permissions tests inspect actual Windows ACLs; the POSIX mode assertion remains active on POSIX. Tests use only synthetic files and offline fixtures.
- Existing case/history records and PII source-span behavior remain unchanged.

## Environment recovery
The first uv dependency installation failed while replacing editable-project metadata. The partial old environment was preserved inside ignored var/windows-fix-venv-backup, then a fresh .venv was created. OneDrive refused hardlinks, so installation was completed with UV_LINK_MODE=copy; README documents the portable setup command. No backup or user credential file was deleted.

## Sources
- Python zoneinfo: https://docs.python.org/3/library/zoneinfo.html
- Microsoft CreateFileW: https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew
- Microsoft security descriptors: https://learn.microsoft.com/en-us/windows/win32/api/sddl/nf-sddl-convertstringsecuritydescriptortosecuritydescriptorw

## Handoff
All changes remain on feature/phase3-pii-handling with the preserved PII work. User has not authorized staging, committing or pushing. Request native macOS test evidence before claiming both platforms verified; do not claim complete PII recognition or injection immunity.


## Review note about Git status

With the new attributes still uncommitted, this checkout continues to mark 18 restored data paths M in short status even though `git diff -- data/` is empty. Each repaired file is byte-identical to its HEAD blob and freeze hash. `git update-index --really-refresh` did not clear those flags and did not change any staged object IDs. Do not mistake the status flags for new evaluation data, regenerate hashes, or silently discard the attribute fix. Recheck raw hashes/diffs when the user later authorizes staging. The current index has no staged changes.


## Checkpoint authorization 2026-11-15

The user approved committing and pushing this verified PII/Windows/evaluation checkpoint. Earlier no-commit/no-push notes record the work history and are superseded for this checkpoint only. Push to feature/phase3-pii-handling; the user opens/merges the PR. Do not start a separate branch while this checkpoint is unmerged without an explicit stacked-work decision.
