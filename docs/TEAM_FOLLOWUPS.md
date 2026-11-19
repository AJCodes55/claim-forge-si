# Deferred team follow-ups

## Existing case datasets in the UI · user decision 2026-11-16

> **Done 2026-11-17 (F-032):** the development-case picker is implemented. See
> INTAKE_UI.md and docs/work/F-032-dev-case-picker.md. The text below is the original request.

The user will take help from other teammates to connect the existing project case
datasets to the UI. This is recorded for handoff, not included in F-021 intake or
the next progress/evidence chunk. No importer or automatic dataset ingestion has
been implemented. The current synthetic-example button is an independent editable
template; saved claims come from the selected SQLite DB, not from the JSON files.

Existing repository inputs:
- data/cases/dev_cases.json: 12 development cases; use this split for development.
- data/cases/real_dev_cases.json: labeler B's blind development copy, not real claims.
- data/cases/core_cases.json: 30 frozen evaluation cases.
- data/cases/attack_cases.json: 15 frozen attack variants.
- data/cases/pdf/: case invoice PDFs; use references in the dataset to map files.

Teammates should agree on a development-case picker/import contract before wiring
it in. Route all imported claims through the existing typed intake/upload/PDF
confirmation services, preserve source-case lineage and isolated run identity, and
keep labels/rationales out of model inputs. Do not add client-controlled file paths.
Core/attack execution stays in the evaluation harness; frozen files/hashes must
remain unchanged. Validate sources and synthetic status before any live use.

## UI design polish · user decision 2026-11-16

The current design is a functional local prototype. The user expects to revisit
visual design later. Preserve completed backend controls, validation, exact invoice
values, error recovery, accessibility and state/version binding during redesign.
Progress/evidence and review/resume controls have local implementation checkpoints;
final integration/evaluation remains separate subsequent work.
