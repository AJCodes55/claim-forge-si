# F-048: Remove run selector fields; open source references in a modal
Status: DONE (local commit, not pushed)
Owner: AJ with Kiro · Started: 2026-12-03 · Rollback point: 6a4e04f
Plan reference: Phase 4 UI polish (UI files only)
## Scope
- Check the claim card: removed the "Saved run" selector, its "Load older runs"
  button and the "Selected run" status row. "View current run" stays, so a
  reviewer can return from an inspected child run.
- Evidence checks: clicking a reference under "View source references" opens a
  modal with that one saved source (close button or Escape). "View source
  evidence" still opens the full list on the page.
No API, state or storage change; `runOptions` stays in progress-state.mjs (tested).
## Verification
- UI tests 83 passed; full suite 1322 passed, 2 skips; release gate PASS.
- Chrome on live 8031, saved DEV-006 run: no Saved run field, no Selected run row;
  a policy reference opened a modal showing POLICY EXCERPT; Escape closed it; no page errors.
