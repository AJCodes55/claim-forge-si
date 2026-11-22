# AI use disclosure (draft for the report)

Draft from the repository's decision log and work files. The team should check it,
add anything not recorded here, and adapt it to the course's required format.

## Building the system

- Most application code, tests and documentation were written by AI coding agents
  (Kiro; confirm which other agents were used in earlier phases) working under the team's
  direction. The team set scope, made design decisions (docs/DECISIONS.md),
  reviewed changes, approved every commit, push and merge, and ran the checks.
- Agents worked under written rules (AGENTS.md, docs/CONSTRAINTS.md): no real
  personal data, no tuning on held-out cases, no new dependencies or live model
  runs without approval, and every claim backed by a test or recorded measurement.
- F-034 (clause-specific checker) and F-035 (continuation of stopped evaluation
  runs) were implemented with a separate LLM agent at AJ's request (D-081–D-083).

## The system under test

- The application itself calls the course-managed gpt-5-nano for recommendations
  and for semantic citation checking. Triage outcomes are decided by trusted code
  rules, never by the model (CONSTRAINTS.md never-rule 5).

## Data and labels

- The synthetic cases and first-round labels were drafted with AI assistance; a
  teammate independently labeled a blinded copy, and both labelers agreed on all
  30 core and 15 attack cases (data/cases/FREEZE.json). Policy text and weather
  data are real external sources, not generated.

## Human checks

- **PDF invoice reviews**: done by AJ, Abhee and Monisha against the PDFs, without
  AI. Ten held-out PDFs, later two development PDFs per follow-up build.
- **Citation grading**: the full 147-row sheet was graded by an external LLM
  (rater `llm-judge`) with a fixed prompt (D-079). One team member hand-graded the
  32-row subset without AI to check it. A first version of that subset had been
  filled in by the LLM; it was identified and discarded, not used.
- **Plan approvals**: every live evaluation run was started only after a human
  approved its exact plan hash and quota.

## Analysis

- Metrics, tables and the safeguards audit were produced by code written by AI
  agents (eval/analysis/analyze.py) and are reproducible from saved outputs.
  Interpretation and wording were drafted with AI assistance and reviewed by the team.

## Report, slides, demo

- Fill in: which parts were drafted with AI and by which tool, and who reviewed them.
