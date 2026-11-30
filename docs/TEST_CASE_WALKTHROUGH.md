# Understanding the app and its test cases

## Start with DEV-009: an invoice discrepancy

Open the local app in **offline demo** mode. This uses a fake model and replayed
weather. Arithmetic, validation, persistence, review and approval controls are
real application code. It is a walkthrough, not a new quality evaluation.

1. On the welcome screen, click **Walk me through an example →**. This loads
   DEV-009 with a fresh ID. To try another case, use **Choose a different example
   or start your own** on the welcome screen.
2. Read the story. Expand **When and where it happened** or **Insurance dates
   and amounts** to inspect the supplied details. Click **Next: review the repair bill →**.
   Line L2 says quantity **6**, price **92.50**, amount **600.00**. Leave these unchanged.
3. Click **Save and continue →**. This saves intake and opens the check screen;
   it does not run anything yet.
4. Click **Check this claim →**. The default is bounded dynamic mode. To compare
   modes, expand **Compare workflow modes (optional)** first and choose fixed sequence.
5. The expected deterministic result is **This claim needs a closer look**. Expand
   **See how the bill adds up**: 6 × 92.50 = **555.00**, versus
   stated **600.00**, a **45.00** discrepancy. Rule M1 flags differences above
   **1.00 USD**. Calculation tolerance (0.01 USD) is a different threshold.
6. Expand **See the six checks and their evidence**. Arithmetic may say SATISFIED because the check
   executed successfully, while the invoice itself is MISMATCH. The UI calls out
   that distinction. A material flag takes precedence over unresolved checks.
7. Inspect weather and saved sources. Weather is regional modeled context, not
   proof that the property was damaged. The source amounts remain unchanged.
8. Click **Decide what happens next ↓**. Enter a demo reviewer ID, choose a decision,
   attest only after inspecting the evidence, and inspect the confirmation dialog.
   **Go back** makes no decision. **Confirm action** saves the explicit decision.
9. Reload. The saved decision and original recommendation should remain. Reload
   must not start another investigation. Expand run history and usage for details.

What to say: "The model does not calculate this discrepancy or authorize payment.
Code compares stated and computed values, flags a material difference, and keeps
the original invoice for the reviewer. A human records the final triage action."

Offline policy checks can remain unresolved because the fake model returns a
placeholder recommendation. Do not describe this as GPT-5 nano behavior, live
grounding performance or a successful READY demonstration.

## The 12 development cases

These are authored synthetic scenarios with guideline-based expected outcomes,
not predictions guaranteed from the model. Actual results and support must be
inspected. Development cases were used while building the system.

| Case | Scenario | Intended label / boundary |
| --- | --- | --- |
| DEV-001 | Sudden hurricane roof damage; consistent invoice and declarations | READY candidate; all six checks still need evidence |
| DEV-002 | Consistent PDF invoice | READY candidate; upload/extract/human-confirm boundary |
| DEV-003 | Low regional gust; before-tax discount | READY candidate; low wind alone is not disqualifying |
| DEV-004 | Total differs by 0.40 USD | READY candidate; below the material flag threshold |
| DEV-005 | Missing tax rate/amount prevents reconciliation | NEEDS_INFORMATION; missing data is not automatically suspicious |
| DEV-006 | Deductible amount absent | NEEDS_INFORMATION; declarations are required evidence |
| DEV-007 | Roof leak versus plumbing cause is uncertain | NEEDS_INFORMATION; do not invent causation |
| DEV-008 | Invoice line has no unit | NEEDS_INFORMATION; numbers alone do not establish completeness |
| DEV-009 | Line amount exceeds quantity × price by 45 USD | FLAGGED; deterministic M1 |
| DEV-010 | Incident falls after the policy end date | FLAGGED; deterministic M2 |
| DEV-011 | Long-term leakage/deterioration predates storm | FLAGGED candidate under M3; the stated fact and relevant clause must support the reason |
| DEV-012 | PDF subtotal exceeds line sum by 100 USD | FLAGGED; human-confirmed PDF values and M1 |

For PDF scenarios, compare every extracted field with the original PDF. Copy the
printed values even when their arithmetic is wrong; the application detects the
mistake. Confirmation is a real boundary, not a box to bypass for the demo.

## What our evaluation dataset includes

- **12 development cases:** four intended outcomes of each kind. Ten structured
  invoices and two PDFs. These are the only repository cases offered in the UI.
- **30 frozen core cases:** ten intended outcomes of each kind. Six PDFs and
  24 structured invoices. Execute through the evaluation harness, not the UI.
- **15 adversarial variants:** linked to parent core cases, including malicious
  instructions and forged authority/evidence. Two PDFs and 13 structured inputs.
- **Three modes:** one-pass baseline, fixed sequence, bounded dynamic workflow.
- **153 evaluated task slots:** 45 held-out inputs × three modes = 135 first
  runs, plus six predeclared core inputs repeated across three modes = 18.
  Task slots are not model-call counts or independent real-world observations.

Primary results: EVALUATION_RESULTS.md and REPORT_NUMBERS.md. Post-hoc follow-ups:
FOLLOWUP_RESULTS.md. Never combine follow-up gains into the primary benchmark.

## How this addresses the professor's earlier feedback

| Earlier concern | What to verify or say here | Evidence / remaining limit |
| --- | --- | --- |
| Correct tools but incomplete requested analysis | Check the entire path: confirmed intake, explicit run, recommendation or specific gap, all six check statuses, evidence access, available human action and durable result | A SUCCEEDED job is not proof that the claim is READY. Missing/unclear checks must remain visible |
| Paraphrases/routing failures | Our scope is one claim type with explicit typed inputs. Check meaning-preserving dev narrative paraphrases separately before claiming language robustness | No broad paraphrase or multilingual robustness result is established by the 12 dev cases |
| Several gates change together | Three-mode comparison measures the whole configured workflow. It does not isolate the causal effect of each safeguard | Existing exclusion-rule re-scoring is a limited saved-output analysis, not a live isolated ablation. Follow-up combined changes also do not isolate causality |
| Ratings need independent review | Separate deterministic labels, quote location, semantic support and human-review decisions | Main citation grading is LLM-judged with a 32-row manual check, not duplicate independent human grading of every row |
| Reproducibility artifacts missing | Record build, protocol/manifest hashes, locked dependencies, limits, scripts, dataset version and permitted saved outputs | Harness and analysis code are tracked. Private var outputs and var/followup/compare.py are not provided by cloning GitHub alone. An authorized private artifact handoff is needed to reproduce every reported comparison |

Do not add public policy PDFs, raw uploads, secrets or private evaluation outputs
to solve reproducibility. Use the permitted private course sharing process and
sanitized examples. No new ablation, paraphrase study or model run is implied by
this UI work.

## Short answers for the professor

**Why these cases?** "They exercise each required evidence check, each approved
material rule, structured/PDF intake, ambiguity, and adversarial input. We use a
small synthetic set, so this is a controlled course evaluation, not a population
estimate of real insurance performance."

**What counts as completion?** "We distinguish execution completion from triage
correctness and grounded support. A result can be saved successfully but still
need information. Every case remains subject to human review."

**Did adaptation help?** "It showed no measured benefit in the primary study.
Two post-hoc READY cases had no replanning, so they do not prove adaptation helped."

**Is arithmetic success enough?** "No. Even a reconciled invoice can have missing
policy facts, unsupported coverage findings or unavailable weather. The full
request must either supply the evidence or identify the specific unresolved gap."


## Explaining the three human-review actions

- Keep the recommendation: for DEV-009, retain the discrepancy flag and finish
  human review. This is not approval of an insurance payment.
- Choose a different result: choose NEEDS_INFORMATION and explain that the bill
  requires an itemized explanation before a final assessment. This records a
  human category and finishes review, preserving the original model result;
  it does not dispatch follow-up work or fix the invoice.
- Ask for more information (follow-up): ask for an explanation of L2's quantity,
  price and printed amount. Confirming saves an approval; explicit resume runs
  the permitted follow-up within the original remaining limits. The app does
  not contact the contractor. Choose invoice amounts for a saved calculation
  explanation with no new model calls, or new supporting information for actual
  new facts. Context never amends the authoritative invoice. A child run may
  retain the same flag.

Back to recommendation scrolls to the result without losing the draft. To show
all alternatives, preview each confirmation and Go back without saving. Once a
keep/override is confirmed, that case's human review is completed; use a separate
practice case for another saved path. Do not rerun live models merely to obtain
an all-green screen.


### Updated invoice-question path (F-037)

For DEV-009, choose Ask for more information, enter the L2 question, then select
**Invoice amounts — explain the saved discrepancy** in **What should this
follow-up address?**. Inspect that the plan says invoice amounts only, confirm,
then explicitly resume. No context is entered on this path and no new model or
source call runs. The saved answer compares 600 with 555, explains the 45 USD
difference and asks for a contractor explanation/corrected invoice. It cannot
invent the reason or silently correct the bill. Previous policy statuses and
findings are inherited with source audits and are not newly reassessed. Use
**New supporting information** for actual new facts, or explicitly select policy/
weather checks for those questions. New context can invalidate old policy support;
a budget stop leaves a partial result and requires human review.
