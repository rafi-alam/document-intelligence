"""Failures while talking to the language model."""


class LlmError(Exception):
    """retryable says whether the same request may succeed later."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        retry_after_seconds: int = 0,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


class LlmTooLongError(LlmError):
    """The text or the answer does not fit, so a smaller piece must be sent."""

    def __init__(self) -> None:
        super().__init__(
            "llm_input_too_long",
            "The language model could not take or finish a piece of this document. "
            "Lower LLM_PART_CHARACTERS or choose a model with a larger limit.",
        )
