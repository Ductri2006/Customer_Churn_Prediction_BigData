class ChurnPipelineError(Exception):
    """Base exception for expected pipeline failures."""


class ContractError(ChurnPipelineError):
    """Raised when data or an artifact violates a published contract."""


class ReconciliationError(ChurnPipelineError):
    """Raised when job counters cannot be reconciled."""
