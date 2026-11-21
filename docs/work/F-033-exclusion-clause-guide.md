# F-033: exclusion clause guide (follow-up experiment)

Status: IN PROGRESS (code verified offline; development runs pending)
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
