"""The interview of an `intake_create_task` call, read strictly."""

from __future__ import annotations

from typing import Any

from ._contract_input import MAX_CONVERSATION_LINES, malformed_conversation_line_field
from ._generated import ConversationLine
from ._task_error import TaskError


def to_conversation(value: Any) -> list[ConversationLine]:
    """
    The call's interview.

    A malformed line refuses the whole call rather than being dropped: a record
    of what was said is only worth having whole. A refusal names the line and
    field, never the text, which is the requester's own words.

    Raises `TaskError` `INVALID_INPUT`.
    """
    if not isinstance(value, list) or len(value) > MAX_CONVERSATION_LINES:
        raise TaskError(
            "INVALID_INPUT",
            f"conversation must be a list of at most {MAX_CONVERSATION_LINES} messages",
        )

    conversation: list[ConversationLine] = []

    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise TaskError("INVALID_INPUT", f"conversation[{index}] must be an object")

        field = malformed_conversation_line_field(item)

        if field is not None:
            raise TaskError(
                "INVALID_INPUT", f"conversation[{index}].{field} is missing or malformed"
            )

        conversation.append({"role": item["role"], "text": item["text"]})

    return conversation


def to_conversation_truncated(value: Any) -> bool:
    """
    Whether the host shortened the conversation; `False` when it does not say.

    Raises `TaskError` `INVALID_INPUT`.
    """
    if not isinstance(value, bool):
        raise TaskError("INVALID_INPUT", "conversationTruncated must be a boolean")

    return value
