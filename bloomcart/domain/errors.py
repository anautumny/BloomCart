"""Application errors shared by UI orchestration and persistence adapters."""

class Unauthorized(Exception): pass


class Forbidden(Exception): pass


class StorageUnavailable(Exception): pass


class Conflict(Exception): pass


class LoginLimited(Exception): pass


class ValidationError(ValueError):
    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("Check the highlighted fields.")
