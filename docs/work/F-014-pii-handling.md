# F-014: Phase 3 basic PII handling

Status: DONE LOCALLY for basic synthetic-only scope; commit/push approval pending
Started: 2026-11-14 | Branch: feature/phase3-pii-handling | Rollback point: 28c906e
Plan reference: 3A, 3B, PII portions of 3E; SRS SEC01/SEC04.

## Working agreement
Local changes only. Do not commit or push until the user explicitly approves. No live model calls or frozen dataset changes.

## Scope
Dependency-free contextual PII detection, configured identifiers, precise location removal, versioned model/export projections, citation-span preservation and fail-closed boundaries. Detection is bounded and fallible; synthetic-only use remains. Injection defenses and durable recovery are separate features.

## Baseline
- Native Windows initial pytest collection failed because Python could not find IANA timezone data. Reused existing Codex runtime tzdata through PYTHONTZPATH; no dependency/lock change.
- Existing full suite then failed in Windows upload paths (os.O_NOFOLLOW missing) and frozen-file hashes (working checkout uses core.autocrlf=true). These failures predate PII changes. Frozen files were not modified, regenerated or re-frozen.

## Steps
- [x] Add bounded contextual detector with explicit limits and no model/network use.
- [x] Extend versioned projections and protect exact coordinates and structured PII fields.
- [x] Capture real outbound fake-client requests and shared exports; test failures, reload and citation restoration.
- [x] Run targeted and broader regression checks; record baseline failures separately.

## Verification
- Initial pre-change suite after existing runtime timezone configuration: 35 baseline failures (605 tests passed); no PII code had changed.
- Focused final check: `uv run pytest -q tests/test_pii.py tests/test_evidence_masking.py tests/test_evidence_boundaries.py tests/test_exports.py tests/test_contracts.py --tb=short` -> 110 passed (1.45 s), using existing runtime PYTHONTZPATH.
- Full regression after implementation, before the final additional contract fixture/verifier-capture test: 631 passed, 35 failed (35.79 s). The failures are the same frozen-file/POSIX upload failures seen before implementation; full local acceptance is not green.
- Canonical Git-byte audit: 18 working-copy frozen-hash mismatches, zero canonical Git-object mismatches. No frozen file was rewritten.
- `git -c core.whitespace=cr-at-eol diff --check`: passed; original tracked CRLF endings were preserved in the two files that use them, avoiding whole-file diff noise.
- No live provider/weather calls; no new dependency/lockfile changes; no staging, commits or pushes.

## Decisions and limits
- D-050 and `docs/PII.md` describe masking version v2, legacy private-read/fresh-preparation behavior, detector bounds and known recall limits.
- Kept existing HMAC/source-span restoration and canonical evidence unchanged. Discovery in preparation propagates known identities to later bare mentions.
- Automatic prefixed claim IDs intentionally supersede two old exact-configuration-only expectations; regression tests now verify whole-identifier masking instead of a partial replacement.
- Fixed an observed false positive on `policy-text-v1` by requiring a digit in the first prefixed ID component.
- The scanner is heuristic: previously unseen bare names, unusual addresses and obfuscated/multilingual inputs remain outside reliable coverage. Synthetic-only use remains; the second scan shares these limitations.

## Pick-up notes
Do not commit or push until explicit user approval. B-002 resolved the Windows prerequisites: full suite now 673 passed, two file-symlink-privilege skips. Existing data hashes and upload protections are preserved; no Codex timezone path is needed. PII recall limits remain, and native macOS evidence is pending. Next Phase 3 feature is injection defense only after PII review; durable recovery/resume is not part of F-014.


## Evaluation and closeout 2026-11-15
- Added a separate PII corpus and evaluator, independent of the frozen insurance benchmark: 41 development, 41 sealed holdout, 12 declared challenge cases. Labels/offsets were authored without scanner predictions; fixture SHA-256 is checked before evaluation.
- Development before fixes: precision 90.3%, recall 82.4%, whole-entity coverage 85.3%. Fixed five coverage gaps plus address-boundary punctuation using development only.
- First holdout evaluation after fixes: 34/34 exact entities, no extra entities, 10/10 clean controls unchanged. Development likewise has no misses/extras.
- Challenge: 1/11 exact entities, ten misses and one over-redacted phrase. Aggregate across all 94: 69 TP, 10 FN, 1 FP; 98.6% precision, 87.3% recall. No failure was dropped. Template-based holdout is not unseen-syntax or independent human validation. Synthetic-only restriction remains.
- Current masking version v3 and scanner v2; legacy records remain private-read compatible and must be reprepared for dispatch/export. Added a matching contract fixture.
- Full Windows offline suite: 682 passed, 2 file-symlink privilege skips (36.20 s). Then improved evaluator unit isolation: 8 evaluator tests passed (0.28 s); no application change after the full run. Metric tests do not require current detector weaknesses to persist.
- Report and reproducible commands: `eval/pii/README.md`. No model/network calls during evaluation; original frozen claim hashes remain intact.
- Closeout: basic PII chunk is ready for next Phase 3 feature within the declared synthetic scope. Native macOS validation can follow before integration. Nothing staged, committed or pushed; wait for user approval.


## Checkpoint authorization 2026-11-15

The user approved committing and pushing this verified PII/Windows/evaluation checkpoint. Earlier no-commit/no-push notes record the work history and are superseded for this checkpoint only. Push to feature/phase3-pii-handling; the user opens/merges the PR. Do not start a separate branch while this checkpoint is unmerged without an explicit stacked-work decision.
