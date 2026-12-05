class LLMError(Exception):
    """An LLM failure with a message that is safe to show to the candidate."""

    def __init__(self, user_message: str, retryable: bool = False):
        super().__init__(user_message)
        self.user_message = user_message
        self.retryable = retryable
