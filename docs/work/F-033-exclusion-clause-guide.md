# F-033: exclusion clause guide (follow-up experiment)

Status: DONE (negative result recorded; further steps need a new decision)
Owner: AJ with Kiro · Started: 2026-11-21 · Rollback point: 74e4068 (main after PR #27)
Branch: feature/followup-exclusion-presentation
Plan reference: follow-up to Phase 5 results; NOT part of the frozen evaluation.

## Scope
Separately labeled follow-up, designed after seeing the frozen results. The frozen
run (build 13347ac) never reached READY: POLICY_EXCLUSIONS stayed open because the
model quoted real text from the wrong clause of a correct, multi-clause chunk
(e.g. earth movement for "no neglect"). Retrieval already returns all three clauses.

Change: the recommendation prompt gets `exclusion_clause_guide`: for wear and tear,
neglect and faulty workmanship, the evidence_id holding the clause and exact quote
candidates cut by code from that excerpt (src/adjudicator/retrieval/exclusion_guide.py).
Prompt version baseline-v11-exclusion-clause-guide. No new retrieval, model call,
tool, permission, loop or rule. Verifier, required checks, M1–M3 and readiness are
unchanged. Out of scope: the verify/retrieve/reverify loop (possible later step).

## Steps
1. [x] Guide module, prompt view/instructions, version, trace contract literal
2. [x] tests/test_exclusion_guide.py
3. [ ] Development runs (12 cases x 3 modes): frozen build 13347ac (before) and this build (after)
4. [ ] Results doc, labeled as follow-up on development cases

## Verification
- tests/test_exclusion_guide.py 6 passed: correct clause per topic on the pinned
  policy (and not the neighbouring clause), exact/bounded/unique quotes, missing
  clause stays visible, guide reaches the prompt, guided quotes bind and reach READY
  under the unchanged rules, neglect stated in facts still flags (M3), an
  unsupported "no neglect" cannot become READY.
- Full suite before the final assertion fix: 1298 passed, 1 failed (that new
  assertion), 2 Windows-only skips. After fix: see commit; release gate PASS.

## Pick-up notes
Development cases were used to build the system, so follow-up numbers are optimistic
and not held-out accuracy. Frozen results remain the primary results.

## Run setup (2026-11-21)
- Before (build 13347ac): git worktree var/followup/build-13347ac (own locked env,
  copies of protocol-ast7zlwd and the confirmed review workspace). Frozen dev plan
  var/followup/build-13347ac/var/evaluation/execution-4ynx9e1c, plan_sha256
  3918b5e64394226436dc30471b2af9c70384af5168e2cb02c29b9836b94016f6, 36 tasks,
  limits 150 calls / 1,200,000 output tokens. Awaiting AJ's hash approval.
- After (build 8f77d82): protocol var/evaluation/protocol-_vekagt9; review workspace
  var/evaluation/pdf-review-4ot_p14c (DEV-002 Abhee, DEV-012 Monisha), share zips
  in its share/ folder. Freeze after both reviews are confirmed.
- No commits on this branch until the after-run freeze (a new HEAD makes the
  after protocol and reviews stale). Docs edits stay uncommitted meanwhile.

## Results (2026-11-21)
Both runs executed once under AJ's hash approvals; 36/36 saved each. No outcome
change: 7/12 every mode, 0 READY, exclusions unresolved in all 24 fixed/dynamic tasks.
The guide fixed clause targeting (wear and tear quoted correctly 22x vs 4x) but
(1) the two non-adjacent workmanship candidates were joined by the model and never
bound (guide defect), and (2) the checker marked 39 correct wear/neglect statements
UNSUPPORTED by misreading NO_EXCLUSION. See docs/FOLLOWUP_RESULTS.md. Reviews:
DEV-002 Abhee, DEV-012 Monisha, both confirmed unchanged.
