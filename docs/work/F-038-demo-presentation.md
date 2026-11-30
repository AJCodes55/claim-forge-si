# F-038: Demo presentation polish

Status: implemented in a separate local preview. Base: `6d53b96`.

## Scope

Use navy, cobalt and cool neutrals. Shorten repeated guidance throughout the
demo while keeping required attestations, data provenance and actionable errors.
Show the billed, calculated and difference values alongside the recommendation.
Keep the detailed evidence available through expandable sections.

## Verification

- 76 UI tests passed and all three changed JavaScript modules passed syntax checks.
- The isolated offline server ran the synthetic DEV-009 workflow through its
  published interface. Intake was saved before the explicit start. The result
  flagged a difference of USD 45.00 (600.00 billed and 555.00 calculated) and
  reached human review.
- Browser rendering was not verified. The browser testing session failed to start.
- The repo write grant was unavailable and the private remote could not be
  rechecked. Roll back the preview by using the original local checkout.

### Review form follow-up

Rollback point for this UI fix: the F-038 preview before this follow-up.

Required review inputs now display specific, focused validation messages beside
the submit button. Accepting a recommendation opens a named confirmation dialog
before saving. The form hint matches the existing two-character minimum.

All 77 UI tests passed. Coverage includes a missing reviewer, an unchecked
attestation, and submitting only after confirmation. The preview served the
revised files and the user's case remained awaiting review. Browser automation
was unavailable.
