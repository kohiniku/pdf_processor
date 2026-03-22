class AppError(Exception):
    def __init__(self, user_message: str, *, log_message: str | None = None) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.log_message = log_message or user_message
