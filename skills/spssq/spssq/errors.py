class AppError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


class NotDispatched(AppError):
    """The IBM worker confirmed that the edit never reached the client."""
