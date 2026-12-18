
class IntegrationError(Exception):
    """The integration failed before the operation was executed."""


class IntegrationOutcomeUnknownError(IntegrationError):
    """The operation may have been executed, but its outcome is unknown."""
