"""
The attachment rules as `intake_create_task` publishes them, so the limits live
only in `spec/` and both SDKs judge a file the same way.
"""

from __future__ import annotations

from typing import Any

from jsonschema.validators import validator_for  # type: ignore[import-untyped]

from ._generated import TOOL_CONTRACTS
from .contract import CREATE_TASK_TOOL

_INPUT_SCHEMA: dict[str, Any] = next(
    tool["inputSchema"] for tool in TOOL_CONTRACTS if tool["name"] == CREATE_TASK_TOOL
)

_ATTACHMENT_CHECKS: dict[str, Any] = {
    field: validator_for(schema)(schema)
    for field, schema in _INPUT_SCHEMA["definitions"]["TaskAttachment"]["properties"].items()
}

MAX_ATTACHMENTS: int = _INPUT_SCHEMA["properties"]["attachments"]["maxItems"]


def malformed_attachment_field(attachment: dict[str, Any]) -> str | None:
    """
    The first field of an attachment that is missing or breaks the contract, or
    `None` when every one is sound. Only the name: the value may be a signed URL.
    """
    for field, check in _ATTACHMENT_CHECKS.items():
        if field not in attachment or not check.is_valid(attachment[field]):
            return field

    return None
