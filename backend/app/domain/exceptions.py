class PWAdaptException(Exception):
    """Base exception for all domain errors."""
    pass


class SampleNotFoundException(PWAdaptException):
    """Raised when requested water sample cannot be found."""
    pass


class DecisionNotFoundException(PWAdaptException):
    """Raised when requested decision record cannot be found."""
    pass


class InvalidDataException(PWAdaptException):
    """Raised when input water data is corrupted, invalid, or missing critical fields."""
    pass


class UnauthorizedActuationException(PWAdaptException):
    """Raised when hardware actuation is attempted without engineer approval."""
    pass


class SafetyInterlockTrippedException(PWAdaptException):
    """Raised when physical hardware interlocks prevent actuation."""
    pass


class ModelNotConfiguredException(PWAdaptException):
    """Raised when REAL mode is requested but the team's real model has not been delivered or configured."""
    def __init__(self, slot_name: str, team: str, message: str = ""):
        self.slot_name = slot_name
        self.team = team
        super().__init__(message or f"Real model for '{slot_name}' (Team: {team}) is NOT_CONFIGURED. Switch to DEMO mode or configure real model weights.")


class UnauthorizedAccessException(PWAdaptException):
    """Raised when an operator attempts to access a conversation or report owned by another user."""
    pass
