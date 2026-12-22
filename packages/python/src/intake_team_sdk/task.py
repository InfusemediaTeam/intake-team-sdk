"""Creation and status input read strictly, and a team's answers checked."""

from __future__ import annotations

import re
from typing import Any, cast

from ._contract_input import (
    MAX_ATTACHMENTS,
    MAX_CONVERSATION_LINES,
    malformed_attachment_field,
    malformed_conversation_line_field,
)
from ._contract_output import is_task_reference, is_task_status
from ._generated import (
    ConversationLine,
    CreateTaskInput,
    TaskAttachment,
    TaskReference,
    TaskStatus,
    TaskStatusResult,
    ToolErrorBody,
    ToolErrorCode,
)
from ._text import js_length, non_blank
from .draft import to_intake_draft

# Mirrors `CreateTaskInput.idempotencyKey` in `spec/`. `fullmatch`, because `$`
# in Python also matches before a trailing newline.
_IDEMPOTENCY_KEY = re.compile(r"[A-Za-z0-9._:-]{1,128}")

_MAX_USER_ID_LENGTH = 128

_MAX_TASK_IDS = 50

_MAX_TASK_ID_LENGTH = 256

_MISSING: Any = object()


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


def to_create_task_input(args: Any) -> CreateTaskInput:
    """
    Reads `intake_create_task` arguments.

    Strict where a draft is lenient: a draft that cannot be read only fails
    readiness, but a task created without a stable key or a requester cannot be
    deduplicated or attributed, so either one refuses the call. So does a
    malformed attachment or conversation line: dropping it would lose a file, or
    part of the record, without a word.

    Raises `TaskError` `INVALID_INPUT`.
    """
    source = args if isinstance(args, dict) else {}
    requester = source.get("requester")
    requester = requester if isinstance(requester, dict) else {}
    idempotency_key = source.get("idempotencyKey")
    user_id = requester.get("userId")
    email = requester.get("email", _MISSING)

    if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(
        idempotency_key
    ):
        raise TaskError("INVALID_INPUT", "idempotencyKey is missing or malformed")

    if (
        not isinstance(user_id, str)
        or len(user_id) == 0
        or js_length(user_id) > _MAX_USER_ID_LENGTH
    ):
        raise TaskError("INVALID_INPUT", "requester.userId is missing or malformed")

    if email is not None and not isinstance(email, str):
        raise TaskError("INVALID_INPUT", "requester.email must be a string or null")

    return {
        "idempotencyKey": idempotency_key,
        "draft": to_intake_draft(source),
        "requester": {"userId": user_id, "email": email},
        "attachments": (
            _to_attachments(source["attachments"]) if "attachments" in source else []
        ),
        "conversation": (
            _to_conversation(source["conversation"]) if "conversation" in source else []
        ),
        "conversationTruncated": _to_conversation_truncated(
            source.get("conversationTruncated", False)
        ),
    }


def _to_attachments(value: Any) -> list[TaskAttachment]:
    """
    The call's files.

    A refusal says which file and field, never the value, which may be a signed
    URL. A repeated id is refused too: a department recognises a file it already
    uploaded by its id, so it would skip the second one.
    """
    if not isinstance(value, list) or len(value) > MAX_ATTACHMENTS:
        raise TaskError(
            "INVALID_INPUT", f"attachments must be a list of at most {MAX_ATTACHMENTS} files"
        )

    attachments: list[TaskAttachment] = []
    seen: set[str] = set()

    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise TaskError("INVALID_INPUT", f"attachments[{index}] must be an object")

        field = malformed_attachment_field(item)

        if field is not None:
            raise TaskError(
                "INVALID_INPUT", f"attachments[{index}].{field} is missing or malformed"
            )

        if item["id"] in seen:
            raise TaskError(
                "INVALID_INPUT", f"attachments[{index}].id repeats an earlier attachment's id"
            )

        seen.add(item["id"])
        attachments.append(
            {
                "id": item["id"],
                "fileName": item["fileName"],
                "contentType": item["contentType"],
                # JSON Schema counts 1.0 as an integer, as JavaScript does.
                "sizeBytes": int(item["sizeBytes"]),
                "downloadUrl": item["downloadUrl"],
                "expiresAt": item["expiresAt"],
            }
        )

    return attachments


def _to_conversation(value: Any) -> list[ConversationLine]:
    """
    The call's interview.

    A malformed line refuses the whole call rather than being dropped: a record
    of what was said is only worth having whole. A refusal names the line and
    field, never the text, which is the requester's own words.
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


def _to_conversation_truncated(value: Any) -> bool:
    """Whether the host shortened the conversation; `False` when it does not say."""
    if not isinstance(value, bool):
        raise TaskError("INVALID_INPUT", "conversationTruncated must be a boolean")

    return value


def to_task_ids(args: Any) -> list[str]:
    """Raises `TaskError` `INVALID_INPUT`."""
    task_ids = args.get("taskIds") if isinstance(args, dict) else None

    if (
        not isinstance(task_ids, list)
        or len(task_ids) == 0
        or len(task_ids) > _MAX_TASK_IDS
        or not all(
            isinstance(task_id, str)
            and len(task_id) > 0
            and js_length(task_id) <= _MAX_TASK_ID_LENGTH
            for task_id in task_ids
        )
    ):
        raise TaskError(
            "INVALID_INPUT", f"taskIds must list 1 to {_MAX_TASK_IDS} task ids"
        )

    return list(task_ids)


def checked_task_reference(task: Any) -> TaskReference:
    """
    A department's own task reference, checked before it leaves the server.

    Held to the output schema, and its `id` and `displayKey` must not be blank.
    A malformed one is the department's bug, so it is reported as `INTERNAL`
    here rather than as a schema failure inside the host.
    """
    if not (
        is_task_reference(task)
        and non_blank(task.get("id"))
        and non_blank(task.get("displayKey"))
    ):
        raise TaskError("INTERNAL", "The department returned a malformed task reference")

    return {
        "id": task["id"],
        "displayKey": task["displayKey"],
        "url": task["url"],
        "location": task["location"],
    }


def checked_statuses(result: Any, task_ids: list[str]) -> TaskStatusResult:
    """
    Only statuses for the ids asked about, each held to the output schema with a
    label that is not blank; the rest are dropped.
    """
    asked = set(task_ids)
    listed = result.get("statuses") if isinstance(result, dict) else None
    statuses = [
        status
        for status in (listed if isinstance(listed, list) else [])
        if is_task_status(status) and status["taskId"] in asked and non_blank(status["label"])
    ]

    return {"statuses": cast(list[TaskStatus], statuses)}
