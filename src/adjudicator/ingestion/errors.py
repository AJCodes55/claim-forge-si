"""Typed intake errors. `code` maps to HTTP in Phase 4: INVALID 422, TOO_LARGE 413, NOT_FOUND 404, CONFLICT 409."""


class IntakeError(Exception):
    code = "INVALID"


class UploadTooLarge(IntakeError):
    code = "TOO_LARGE"


class UnsupportedDocument(IntakeError):
    code = "UNSUPPORTED_DOCUMENT"


class NotFound(IntakeError):
    """Unknown artifact/case and wrong-case access share one message so existence is not revealed."""

    code = "NOT_FOUND"


class Conflict(IntakeError):
    code = "CONFLICT"


class ConfirmationRequired(Conflict):
    code = "CONFIRMATION_REQUIRED"
