"""The files of an `intake_create_task` call, read strictly."""

from __future__ import annotations

from typing import Any

from ._contract_input import MAX_ATTACHMENTS, malformed_attachment_field
from ._generated import TaskAttachment
from ._task_error import TaskError


def to_attachments(value: Any) -> list[TaskAttachment]:
    """
    The call's files.

    A refusal says which file and field, never the value, which may be a signed
    URL. A repeated id is refused too: a department recognises a file it already
    uploaded by its id, so it would skip the second one.

    Raises `TaskError` `INVALID_INPUT`.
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
