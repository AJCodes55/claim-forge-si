# Basic PII boundary and measured limitations

## Implemented locally in F-014

The dependency-free scanner runs only locally. It detects email, common US phone and explicit international phone formats, contextual/titled full names, common numbered street addresses, prefixed or labeled claim/policy identifiers, and labeled/paired coordinates. Existing trusted configured identifiers remain supported. Structured identity field values are masked directly.

Preparation discovers contextual identities in narrative, confirmed invoice descriptions and selected policy excerpts and stores them in private masking metadata. Exact submitted coordinates are included in that private configuration. The model never receives that metadata. Per-packet HMAC placeholders remain stable on reload, and discovery enables later bare mentions of the same identity to be masked. Canonical source text and financial arithmetic remain unchanged.

Recommendation requests, semantic-verifier requests and shared evidence exports use the same versioned projection. Precise-location fields are omitted recursively from these views. A final detector/configuration-residue check runs before returning a projected payload. Scanner/projection failures raise a generic manual-handling error and do not fall back to raw output. Private packet/result/SQLite inspection is not a public sharing path; use export-evidence.

## Compatibility

New packets use evidence-view-v2-context-pii. v1 metadata remains parseable for historical private records, but old packets must be prepared again before model dispatch or sharing. Do not mutate or reseal historical evidence in place. Existing 2.3.0 packet serialization is preserved; the independently versioned masking contract gains an additive v2 value and LOCATION classification.

## Limits and intended use

This is basic contextual detection, not general named-entity recognition. Bare previously unseen names, lowercase/unusual name forms, nonstandard or non-English addresses, obfuscated contacts and unsupported scripts may be missed. Over-redaction remains possible. The second scan is defense in depth using the same bounded rules, not an independent guarantee. Keep synthetic-only inputs; no real claimant data is authorized by passing these tests. Do not infer universal precision/recall from selected fixtures.

The scanner rejects individual text values over 200,000 characters; private discovered/configured identifiers are bounded to 100. Errors disclose no source text. Future detection-rule changes require a new masking version and regression/citation tests. Injection detection, persistent recovery, full event tracing and retention operations remain separate Phase 3 work.

## Verification environment

Windows lacks an IANA database in the newly created project environment. Tests used an existing Codex runtime tzdata directory via PYTHONTZPATH, without changing project dependencies or uv.lock. Two pre-existing platform issues prevent a green full local suite: PDF ingestion references POSIX-only os.O_NOFOLLOW, and core.autocrlf=true changes frozen checkout bytes. All 18 mismatched working-copy files match their freeze hashes in canonical Git objects. No frozen file was altered or re-frozen. These issues require a separate explicit fix before full Windows acceptance.


## Windows verification update B-002

The baseline blockers above are now resolved locally: normal `uv run pytest -q --tb=short -rs` reports 673 passed and two privilege-limited file-symlink fixtures skipped. `tzdata` is a user-approved Windows-only dependency; upload creation uses a real current-user ACL on Windows while retaining POSIX protections on macOS/Linux. Frozen hashes are restored without changing data or the manifest; Git attributes prevent future newline conversion. No Codex-specific timezone path is required. macOS still requires a native test run, and PII detection limitations remain unchanged. Nothing is committed or pushed.


## PII evaluation completed 2026-11-15

See `eval/pii/README.md` and its sealed synthetic labels/results. The 41 development cases exposed lowercase Name fields, middle initials, extensions, unpunctuated policy-number labels and integer-coordinate gaps; those were fixed before first evaluating the 41-case holdout. Both conventional-format sets now cover 34/34 labeled entities with no extra redactions and all ten clean controls intact. Twelve separately declared challenge cases retain ten missed entities and one over-redacted non-person phrase. All 94 cases combined: 69/79 entities matched, 10 misses and one extra entity (98.6% precision, 87.3% recall). These values are synthetic, template-based, agent-authored measurements, not independent or real-world privacy validation.

Current versions: `pii-context-v2`, `evidence-view-v3-evaluated-pii`. Legacy v1/v2 remain parseable privately but require fresh preparation before current dispatch/export. Character-level coverage and over-redaction are also recorded. The evaluator uses manually annotated spans and retains all failed cases. Full offline suite: 682 passed, two privilege-related skips; standalone evaluator checks: 8 passed. macOS verification may follow before team handoff.

The basic synthetic-only PII chunk is complete locally. No universal name detection, real claimant use, injection defense, durable recovery or macOS certification is implied. Nothing committed/pushed; next planned chunk is prompt-injection defenses after user direction.
