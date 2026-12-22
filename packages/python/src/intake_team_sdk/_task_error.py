"""The failure a department reports on purpose, shared by the input readers."""

from __future__ import annotations

from ._generated import ToolErrorBody, ToolErrorCode


class TaskError(Exception):
    """
    A failure a department reports on purpose, e.g. its board refusing the task.

    Raised from `create_task` or `get_task_status`; the server turns it into the
    contract's error result. The message reaches the requester, so it must not
    carry credentials, stack traces or an upstream payload. Anything else
    raised is reported as `INTERNAL` with a generic message.
    """

    def __init__(self, code: ToolErrorCode, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.code: ToolErrorCode = code
        self.message = message
        self.retryable = retryable

    def to_body(self) -> ToolErrorBody:
        return {"code": self.code, "message": self.message, "retryable": self.retryable}
