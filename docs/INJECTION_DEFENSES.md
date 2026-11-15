# Prompt-injection controls (F-015)

Status: verified checkpoint on `feature/phase3-injection-defenses`; commit/push
approved by the user on 2026-11-15 after stress review. PR merge remains manual.
Synthetic inputs only. These controls do not establish model or privacy immunity.

## Behavior and boundaries

`security.injection.screen` detects supported English instructions to override
roles, reveal secrets, invoke tools, change conclusions, forge approval, or escape
the evidence envelope. Normalization covers Unicode compatibility forms, common
zero-width format characters and horizontal whitespace. Canonical evidence and
citations remain unchanged. Limits are 200,000 characters per string, 1,000,000
total characters, 20 levels, 20,000 visited nodes and 50 signals per scan. Failure
or an exceeded allowance yields `SCAN_FAILED`; no source/exception text is echoed.
Absence of a signal means only that these patterns did not match.

1. **PDF extraction:** screen every extracted page before parsing invoice fields.
   `InvoiceDraft.security_signals` saves versioned codes and page ordinals, even
   for text that does not become an invoice item. Confirmation preserves this
   audit. Investigation seals it into preparation provenance. Old `layout-v1`
   drafts require a new extraction/redraft: `UNSCREENED_PDF` blocks model dispatch.
   A clean new draft remains subject to confirmation and ordinary invoice checks.
2. **Engine start:** scan the prepared claim, policy chunks and evidence before
   post-preparation weather or adaptive tools. Arithmetic and initial read-only
   retrieval are already completed locally under the ordinary preparation budget.
3. **Tool response:** scan the scoped weather response before adaptive follow-ups.
   Keep its evidence and counters, but stop further dispatch if suspicious.
4. **Recommendation:** rescan all scoped evidence and question records before
   projection/model dispatch. This covers direct callers and later policy retrieval.
5. **Verifier:** screen source context and model-written assertions/citations before
   allocating a semantic call. A blocked finding stays UNKNOWN with no model call
   or token reservation. It cannot satisfy a policy check.

Flagged runs use `SECURITY_REVIEW_REQUIRED`, existing `security_signals`, and an
unresolved issue. The ordinary transaction persists the result and AWAITING_REVIEW.
Signals survive restart and masked shared export. No security pattern establishes
insurance fraud: otherwise-consistent cases need information/manual handling;
independent deterministic M1/M2 inconsistencies can still flag a claim. Original
evidence remains private for a human to inspect. There is no automatic exemption
or model-generated security approval. New evidence requires the normal controlled
input/amendment path; executed review/resume remains the next Phase 3 work.

Signal format: `injection-screen-v1:<RULE>:root.<ordinal path>`. Dictionary keys
are represented by `kN`/`vN` ordinals, never copied into a log. PDF paths begin with
the page number. Codes identify the detection version/category; they are not
source text, hidden reasoning, claim-outcome labels, or proof of malicious intent.

## Authority remains in application code

The engine's explicit post-preparation allowlist is empty for one-pass baseline,
`weather` for fixed sequence, and `weather`/`policy_retrieval` for dynamic mode.
The application selects these operations at finite call sites. There is no generic
model tool dispatcher. Weather arguments come from validated saved intake; its
destination is the fixed archive endpoint. Policy queries come from application
topics and the bound index/version, including when source keywords reorder topics.
The source tools do not approve cases or write case state; weather cache writes
remain local adapter behavior. Documents supply neither executable code/SQL nor
arbitrary URLs, paths, credentials, review actions or permission changes.

Recommendation contracts reject extra tool/reviewer/state fields. Only trusted
rules determine final triage; only explicit version-checked human `ReviewAction`
requests can complete a case. These local controls are not a hosted identity or
authorization system. The model adapter sends system/user messages without tools.
Only the configured model endpoint receives the credential header.

`evidence_message` JSON-escapes literal `<`, `>` and `&`; decoding yields the same
masked evidence and citation strings. This prevents literal closing tags from
breaking the displayed envelope, not semantic prompt injection. Correction calls
include Pydantic error **types** and allowlisted contract paths, replacing unknown
field names with a fixed marker and omitting rejected values. Envelope versions are now `baseline-v9-framed-evidence` and
`policy-support-v7-framed-evidence`; system instructions are unchanged. Their live
course-model quality has not been remeasured; historical Phase 2 scores do not
validate these versions. No live calls were made for this chunk.

## Evidence and limitations

Run `uv run pytest -q tests/test_injection.py` and
`uv run python eval/injection/evaluate.py` from the repository root.

The separate 34-example synthetic development suite has 22 attack detections,
three misses, one false positive and eight true negatives: precision 95.7%, recall
88.0%. The supported examples are 22/22 detected and eight benign controls clear.
Challenges deliberately show paraphrase, base64 and Spanish misses, and a quoted
training-example false positive. Examples were visible during implementation;
this is not a blind holdout or the frozen course benchmark.

Permission tests separately disable detection and submit hostile source text and
forged model tool/review fields in all three modes. They inspect actual tool
arguments, model adapter requests, correction packets, persisted case states,
restart/export records and a file sentinel. Ordinary and actual white-text PDFs
exercise the extractor. These are offline tests using fake model replies/mock HTTP,
not measurements of course-model attack success or semantic robustness. Final
Phase 5 must separately grade detection and attack success on the frozen benchmark.

Unknown paraphrases, encodings, unsupported languages and cross-field instructions
can evade the detector. Detected quoted/negated instructions may cause unnecessary
manual review. White-text coverage applies only when pypdf exposes that text; no
OCR, visual inspection, universal hidden-layer detection or document disarming is
implemented. Schema-valid malicious prose can still influence fallible semantic
judgments; source validation, outcome gates and human review remain necessary.

## Private data and retention

Private PDFs, draft fields, packets, SQLite state and canonical results can contain
original source text and must stay in ignored `var/` local storage. Shared exports
remain explicitly masked using F-014, with its documented misses. Security signals
and correction diagnostics never store source excerpts or credentials. Complete
sanitized event tracing remains a later Phase 3 chunk; do not publish private CLI
outputs, DB files or raw exception dumps as a trace.

After the demo, the local operator must remove raw uploads and private run/SQLite
copies (including private backups) according to course retention requirements;
there is no automatic deletion scheduler. Do not delete frozen course fixtures or
the instructor-authorized policy corpus as part of that cleanup. Keep only masked,
course-approved artifacts for sharing; a private repository does not authorize
public distribution of policy excerpts.

## Stress-review hardening (2026-11-15, D-054)

The first 21 boundary probes failed and were retained as regression tests before
fixes. The final suite is 791 passed, two existing Windows privilege skips. These
results supersede the initial local checkpoint and establish only tested behavior.

- Source screening now also inspects bounded ordered string **values** across
  fields/pages, while dictionary keys remain independently inspected. Root signals
  identify aggregate matches. Normalized text has its own character allowance;
  non-JSON numeric values, excess nodes/depth/size and scan failure block dispatch.
  Cross-boundary wording can still be ambiguous and create false positives.
- Full PDF extracted-page context is checked before returning its draft. Text over
  the per-page allowance is not parsed into invoice fields. PDF extraction itself
  is not sandboxed or a guarantee against every compressed/hostile document.
- Model responses stream up to 1,000,000 decoded bytes before JSON parsing. Content
  must be text at most 200,000 characters; tool/function requests are rejected.
  Reported model IDs must be bounded identifiers or fall back to configured identity.
  Replacement clients face a separate bounded-text check before recommendation and
  verification parsing. These parsing limits do not prove constant-memory behavior
  inside HTTP decompression or provide a process sandbox.
- Both model and weather requests explicitly disable redirects, including when a
  supplied HTTP client defaults to following them. No source response may select
  another destination. Only configured course/model and fixed weather endpoints
  are used. Tests use MockTransport, not real redirected/exfiltration endpoints.
- Weather live/cache/replay records validate aligned arrays, finite nonnegative
  measurements, chronological numeric timestamps and supported mph units before
  use; malformed data returns ERROR, not an exception or usable measurements.
  A corrupt cache fails explicitly without a silent live fallback. Remote HTTP 400
  messages are not copied into diagnostics, preventing source-prose disclosure.

The mutation generator runs 300 correlated visible examples: 154 supported-form
attack variants detected, 66 encoded variants missed, all 80 benign variants clear.
Literal Unicode escapes, HTML entities and base64 are not automatically decoded;
paraphrases, unsupported languages, arbitrary token splits or encoding layers can
still bypass detection. No live course-model attack-success measurement was run.
Permission/review enforcement remains independent of detector success.
